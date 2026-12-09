"""CLI for Milcah.

The v0.2 core is built: ingestion, extraction, ontology construction, recursive
reasoning, counter-framework challenge, fallacy analysis, rounds, metrics,
persistence history, and role-based orchestration. With no subcommand, the CLI
prints the project's purpose and pointers.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from milcah import __version__
from milcah.extraction import RuleBasedExtractor, extract
from milcah.hoglah_extractor import HoglahExtractor, HoglahExtractorConfig
from milcah.ingestion import ingest_file, ingest_text
from milcah.models import SourceType, to_jsonable
from milcah.ontology import build_ontology
from milcah.ontology import to_jsonable as ontology_to_jsonable
from milcah.recursive import make_hoglah_reasoner, recurse_reasoning
from milcah.challenge import challenge_framework, make_hoglah_challenger
from milcah.challenge import to_jsonable as challenge_to_jsonable
from milcah.rounds import make_hoglah_round_steps, run_rounds
from milcah.metrics import compute_metrics, to_jsonable as metrics_to_jsonable
from milcah.fallacy import analyse_fallacies, make_hoglah_fallacy_analyst
from milcah.fallacy import to_jsonable as fallacy_to_jsonable
from milcah.orchestration import OrchestrationConfig, orchestrate
from milcah.orchestration import to_jsonable as orchestration_to_jsonable
from milcah.web_research import WebResearchClient, WebResearchConfig

DEFAULT_STORE_DIR = str(Path.home() / ".milcah" / "snapshots")


def _require_hoglah() -> None:
    try:
        import hoglah  # noqa: F401
    except ImportError:
        print(
            "This command needs Hoglah. Install the extra: pip install 'milcah[hoglah]'",
            file=sys.stderr,
        )
        raise SystemExit(2)

PURPOSE = (
    "Milcah — the Coherence Engine.\n"
    "Recursively pressure-tests frameworks for coherence; it does not decide truth.\n"
    "Guiding question: 'What would have to be true for this to remain coherent?'\n"
)


def _read_source(path: str, source_type: str | None, title: str | None):
    """Ingest from a file path, or from stdin when path is '-'."""
    st = SourceType(source_type) if source_type else None
    if path == "-":
        text = sys.stdin.read()
        return ingest_text(text, title=title, source_type=st or SourceType.DOCUMENT)
    return ingest_file(path, source_type=st, title=title)


def _cmd_ingest(args: argparse.Namespace) -> int:
    framework = _read_source(args.source, args.source_type, args.title)
    if args.json:
        print(json.dumps(to_jsonable(framework), indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print(f"  source_type: {framework.source_type.value}")
        print(f"  segments: {len(framework.segments)}")
    return 0


def _build_extractor(args: argparse.Namespace):
    """Select the extractor: deterministic rule-based (default) or LLM-via-Hoglah."""
    if getattr(args, "extractor", "rule") == "hoglah":
        cfg = HoglahExtractorConfig(
            model=args.model or HoglahExtractorConfig.model,
            embedding_model=args.embedding_model or HoglahExtractorConfig.embedding_model,
            transport=args.transport,
            db_path=args.hoglah_db or HoglahExtractorConfig.db_path,
            timeout=args.timeout,
        )
        models = [m.strip() for m in (args.models or "").split(",") if m.strip()]
        if models:
            from milcah.multi_llm import MultiLLMExtractor

            return MultiLLMExtractor(
                models, config=cfg, per_segment=args.per_segment,
                reconcile=args.reconcile, similarity_threshold=args.similarity,
            )
        return HoglahExtractor(cfg, per_segment=args.per_segment)
    return RuleBasedExtractor()


def _cmd_extract(args: argparse.Namespace) -> int:
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    if args.json:
        print(
            json.dumps(
                {"framework": to_jsonable(framework), "units": to_jsonable(units)}, indent=2
            )
        )
    else:
        counts = Counter(u.type.value for u in units)
        print(f"framework {framework.id}: {framework.title}")
        print(f"  {len(units)} reasoning units from {len(framework.segments)} segments")
        for type_name, n in sorted(counts.items()):
            print(f"    {type_name}: {n}")
        # Multi-LLM: show how many models agreed per unit (agreement distribution).
        if units and "agreement" in (units[0].metadata or {}):
            agree = Counter(u.metadata["agreement"] for u in units)
            dist = ", ".join(f"{k} model(s): {v}" for k, v in sorted(agree.items(), reverse=True))
            print(f"  agreement: {dist}")
    return 0


def _refine_placement(ontology, args):
    """Apply the chosen placement pass: 'llm' (a model debates placement) or
    'mahalath' (delegate to Mahalath's debated ontology). 'structural' = no-op."""
    placement = getattr(args, "placement", "structural")
    if placement == "llm":
        from milcah.ontology_placement import make_placement_runner, refine_placement

        cfg = HoglahExtractorConfig(
            model=args.model or HoglahExtractorConfig.model, transport=args.transport,
            db_path=args.hoglah_db or HoglahExtractorConfig.db_path, timeout=args.timeout,
        )
        return refine_placement(ontology, submit=make_placement_runner(cfg), model=cfg.model)
    if placement == "mahalath":
        from milcah.ontology_debate import debate_placement, make_mahalath_debater

        debate_placement(ontology, make_mahalath_debater(uri=args.mahalath_uri, database=args.mahalath_db))
    return ontology


def _cmd_ontology(args: argparse.Namespace) -> int:
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    ontology = build_ontology(framework.id, units)
    ontology = _refine_placement(ontology, args)
    if args.json:
        print(json.dumps({"framework": to_jsonable(framework), "ontology": ontology_to_jsonable(ontology)}, indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print(f"  {len(ontology.nodes)} nodes, {len(ontology.roots)} root(s)")
        placements = Counter(n.placement.value for n in ontology.nodes.values())
        for state, n in sorted(placements.items()):
            print(f"    {state}: {n}")
        print(ontology.render())
    return 0


def _web_research_client(args: argparse.Namespace) -> WebResearchClient | None:
    if not getattr(args, "web_search", False):
        return None
    return WebResearchClient(WebResearchConfig(
        enabled=True, search_base_url=args.web_search_url, timeout_seconds=args.web_timeout,
        max_results=args.web_max_results, max_pages=args.web_max_pages,
        allow_private_search_endpoint=args.web_allow_private_search_endpoint,
    ))


def _cmd_reason(args: argparse.Namespace) -> int:
    _require_hoglah()
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    ontology = build_ontology(framework.id, units)
    cfg = HoglahExtractorConfig(
        model=args.model or HoglahExtractorConfig.model,
        transport=args.transport,
        db_path=args.hoglah_db or HoglahExtractorConfig.db_path,
        timeout=args.timeout,
    )
    result = recurse_reasoning(
        ontology, expand=make_hoglah_reasoner(cfg, research=_web_research_client(args)),
        max_depth=args.max_depth, max_new_nodes=args.max_nodes,
    )
    if args.json:
        print(json.dumps({
            "framework": to_jsonable(framework),
            "ontology": ontology_to_jsonable(result.ontology),
            "generated": result.generated,
            "stop_reason": result.stop_reason,
        }, indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print(f"  {result.generated} units generated from {result.expanded_nodes} node(s) "
              f"(stop: {result.stop_reason}); {len(result.ontology.nodes)} nodes total")
        print(result.ontology.render())
    return 0


def _cmd_challenge(args: argparse.Namespace) -> int:
    _require_hoglah()
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    cfg = HoglahExtractorConfig(
        model=args.model or HoglahExtractorConfig.model,
        transport=args.transport,
        db_path=args.hoglah_db or HoglahExtractorConfig.db_path,
        timeout=args.timeout,
    )
    challenge = challenge_framework(
        framework, units, generate=make_hoglah_challenger(cfg), model=cfg.model, research=_web_research_client(args)
    )
    if args.json:
        print(json.dumps({"framework": to_jsonable(framework), "challenge": challenge_to_jsonable(challenge)}, indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print(f"  {len(challenge.objections)} objection(s), {len(challenge.counter_frameworks)} counter-framework(s)")
        if challenge.objections:
            print("Objections:")
            for o in challenge.objections:
                tgt = f"  (targets: {o.metadata.get('targets')})" if o.metadata.get("targets") else ""
                print(f"  - [{o.type.value}] {o.text[:70]}{tgt}")
        for cf in challenge.counter_frameworks:
            print(f"Counter-framework — {cf.name}: {cf.summary[:70]}")
            for u in cf.units:
                print(f"    - [{u.type.value}] {u.text[:64]}")
    return 0


def _cmd_fallacy(args: argparse.Namespace) -> int:
    _require_hoglah()
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    cfg = HoglahExtractorConfig(
        model=args.model or HoglahExtractorConfig.model,
        transport=args.transport,
        db_path=args.hoglah_db or HoglahExtractorConfig.db_path,
        timeout=args.timeout,
    )
    report = analyse_fallacies(
        framework, units, generate=make_hoglah_fallacy_analyst(cfg),
        model=cfg.model, max_steps=args.max_steps,
    )
    if args.json:
        print(json.dumps({"framework": to_jsonable(framework), "fallacies": fallacy_to_jsonable(report)}, indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print(f"  {len(report.findings)} fallacy finding(s)")
        for f in report.findings:
            loc = f" @step {f.step_index}: {f.location_text[:50]}" if f.location_text else ""
            print(f"  - [{f.fallacy.value}]{loc}")
            print(f"      {f.explanation[:80]}")
    return 0


def _cmd_rounds(args: argparse.Namespace) -> int:
    _require_hoglah()
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    cfg = HoglahExtractorConfig(
        model=args.model or HoglahExtractorConfig.model,
        transport=args.transport,
        db_path=args.hoglah_db or HoglahExtractorConfig.db_path,
        timeout=args.timeout,
    )
    reason, challenge = make_hoglah_round_steps(cfg, research=_web_research_client(args))
    report = run_rounds(
        framework, units, reason=reason, challenge=challenge,
        max_rounds=args.max_rounds, node_budget=args.node_budget,
        per_round_nodes=args.per_round_nodes,
    )
    if args.json:
        from milcah.ontology import to_jsonable as onto_json

        print(json.dumps({
            "framework": to_jsonable(framework),
            "rounds": [vars(r) for r in report.rounds],
            "stop_reason": report.stop_reason,
            "total_nodes": report.total_nodes,
            "objections": [to_jsonable(o) for o in report.objections],
            "ontology": onto_json(report.ontology),
        }, indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print(f"  {len(report.rounds)} round(s), stop: {report.stop_reason}; "
              f"{report.total_nodes} nodes, {len(report.objections)} objection(s) total")
        for r in report.rounds:
            print(f"    round {r.number}: +{r.new_nodes} nodes, {r.objections} objections, "
                  f"{r.counter_frameworks} counter-framework(s)")
    return 0


def _cmd_metrics(args: argparse.Namespace) -> int:
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    ontology = build_ontology(framework.id, units)
    ontology = _refine_placement(ontology, args)
    if getattr(args, "with_fallacies", False):
        from milcah.fallacy import mark_fallacies

        cfg = HoglahExtractorConfig(
            model=args.model or HoglahExtractorConfig.model, transport=args.transport,
            db_path=args.hoglah_db or HoglahExtractorConfig.db_path, timeout=args.timeout,
        )
        report = analyse_fallacies(framework, units, generate=make_hoglah_fallacy_analyst(cfg), model=cfg.model)
        mark_fallacies(ontology, report.findings)
    metrics = compute_metrics(ontology)
    if getattr(args, "save", False):
        from milcah.persistence import build_snapshot

        snap = build_snapshot(framework, units, ontology, metrics)
        store, where = _open_store(args)
        try:
            snap_id = store.save(snap)
            from milcah.tracing import SNAPSHOT_SAVED, get_witness

            get_witness().emit(
                SNAPSHOT_SAVED,
                trace_id=snap_id,
                summary=f"saved coherence snapshot for '{framework.title}'",
                framework_id=framework.id,
                snapshot_id=snap_id,
                global_coherence=snap.metrics.get("global_coherence"),
            )
            print(f"saved snapshot {snap_id} for framework {framework.id} -> {where}")
        finally:
            _close_store(store)
    if args.json:
        print(json.dumps({"framework": to_jsonable(framework), "metrics": metrics_to_jsonable(metrics)}, indent=2))
    else:
        m = metrics_to_jsonable(metrics)
        print(f"framework {framework.id}: {framework.title}")
        print("  explanatory debt (FR7):")
        for k in ("assumption_load", "bridge_load", "unresolved_load", "dependency_depth", "fallacy_load"):
            print(f"    {k}: {m[k]}")
        print("  coherence (FR9):")
        gc = m.get("global_coherence")
        if gc is None:
            print(
                "    global_coherence: (suppressed — structural scaffold only; "
                f"structural_placement_ratio={m.get('structural_placement_ratio')})"
            )
        else:
            print(f"    global_coherence: {gc}")
        for k in (
            "structural_placement_ratio",
            "breadth",
            "foundation_ratio",
            "ontological_completeness",
            "fracture_density",
            "uncertainty_burden",
        ):
            if k == "structural_placement_ratio" and gc is None:
                continue  # already printed with the suppression note
            if k in m:
                print(f"    {k}: {m[k]}")
        if m.get("placement_scaffold"):
            print(
                "  note: placement_scaffold=true — deterministic type/tree "
                "placement only; global_coherence is not argument quality"
            )
        print("  (excludes popularity / confidence / institutional acceptance / model-agreement)")
    return 0


def _close_store(store: Any) -> None:
    """Close a store if it holds a connection (MongoStore does; JsonFileStore doesn't)."""
    if hasattr(store, "close"):
        store.close()


def _mongo_location(database: str, uri: str) -> str:
    """Host and database only. Userinfo and query strings stay off the page."""
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit(uri)
    host = parts.hostname or ""
    if host and ":" in host:
        host = f"[{host}]"
    if parts.port:
        host = f"{host}:{parts.port}"
    shown = urlunsplit((parts.scheme, host, parts.path, "", ""))
    return f"mongo {database}.snapshots ({shown})"


def _open_store(args: argparse.Namespace):
    """Build the FR10 store the user asked for; returns (store, human-location)."""
    if getattr(args, "store", "json") == "mongo":
        from milcah.store_mongo import make_mongo_store

        store = make_mongo_store(uri=args.mongo_uri, database=args.mongo_db)
        return store, _mongo_location(args.mongo_db, args.mongo_uri)
    from milcah.persistence import JsonFileStore

    return JsonFileStore(args.store_dir), args.store_dir


def _cmd_orchestrate(args: argparse.Namespace) -> int:
    """Role-based multi-LLM orchestration over Hoglah (ADR-001)."""
    _require_hoglah()
    framework = _read_source(args.source, args.source_type, args.title)
    units = extract(framework, _build_extractor(args))
    models = {role: getattr(args, f"{role}_model")
              for role in ("proposer", "challenger", "fallacy", "synthesis")
              if getattr(args, f"{role}_model", None)}
    if getattr(args, "auto_models", False):
        from milcah.model_selection import (
            ROLE_ORDER, assign_diverse_models, filter_reasoning_models,
            make_hoglah_model_lister,
        )

        available = filter_reasoning_models(make_hoglah_model_lister()())
        if available:
            print(f"  auto-models: {len(available)} discovered; assigning distinct models per role")
        else:
            print("  auto-models: none discoverable from Hoglah — unpinned roles use the default")
        models = assign_diverse_models(
            ROLE_ORDER, available, pinned=models,
            default=args.model or OrchestrationConfig.default_model,
        )
    cfg = OrchestrationConfig(
        default_model=args.model or OrchestrationConfig.default_model,
        models=models, transport=args.transport,
        db_path=args.hoglah_db or HoglahExtractorConfig.db_path, timeout=args.timeout,
        max_depth=args.max_depth, max_nodes=args.max_nodes,
        max_claims=args.max_claims, max_steps=args.max_steps, research=_web_research_client(args),
    )
    result = orchestrate(framework, units, config=cfg)
    if args.json:
        print(json.dumps({"framework": to_jsonable(framework),
                          "orchestration": orchestration_to_jsonable(result)}, indent=2))
    else:
        print(f"framework {framework.id}: {framework.title}")
        print("  roles (role -> model):")
        for role, model in result.roles.items():
            print(f"    {role}: {model}")
        print(f"  proposer: +{result.reasoning.generated} nodes ({result.reasoning.stop_reason})")
        print(f"  challenger: {len(result.challenge.objections)} objection(s), "
              f"{len(result.challenge.counter_frameworks)} counter-framework(s)")
        print(f"  fallacy: {len(result.fallacies.findings)} finding(s)")
        m = result.metrics
        print(f"  synthesis: global_coherence={m.global_coherence} fracture_density={m.fracture_density} "
              f"uncertainty_burden={m.uncertainty_burden}")
        print("  (agreement is never scored; disagreement only raises fractures — ADR-001)")
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    """Show a framework's coherence trend over saved snapshots (FR10)."""
    from milcah.persistence import compute_trend

    framework = _read_source(args.source, args.source_type, args.title)
    store, where = _open_store(args)
    try:
        snaps = store.history(framework.id)
    finally:
        _close_store(store)
    trend = compute_trend(snaps)
    if args.json:
        print(json.dumps({"framework_id": framework.id, "trend": trend}, indent=2))
        return 0
    print(f"framework {framework.id}: {framework.title}")
    print(f"  {trend['count']} snapshot(s) in {where}")
    if not snaps:
        print("  (none saved yet — run `milcah metrics <file> --save`)")
        return 0
    for metric, data in trend["metrics"].items():
        arrow = "→" if data["delta"] == 0 else ("↑" if data["delta"] > 0 else "↓")
        print(f"    {metric}: {data['values'][0]} → {data['values'][-1]}  ({arrow} {data['delta']})")
    return 0


def _cmd_specialist(args: argparse.Namespace) -> int:
    """Run the public Tirzah <-> Milcah specialist contract from the CLI."""
    from milcah.contract import SpecialistRequest
    from milcah.specialist import SpecialistConfig, run_specialist

    context = args.context or ""
    if args.context_file:
        context = sys.stdin.read() if args.context_file == "-" else Path(args.context_file).read_text(encoding="utf-8")
    cfg = SpecialistConfig(
        extractor=getattr(args, "extractor", "rule") or "rule",
        orchestration=OrchestrationConfig(
            default_model=args.model or OrchestrationConfig.default_model,
            transport=args.transport,
            db_path=args.hoglah_db or HoglahExtractorConfig.db_path,
            timeout=args.timeout,
            max_depth=args.max_depth,
            max_nodes=args.max_nodes,
            max_claims=args.max_claims,
            max_steps=args.max_steps,
            research=_web_research_client(args),
        ),
    )
    result = run_specialist(
        SpecialistRequest(
            query=args.query,
            mode=args.mode,
            context=context,
            max_iterations=args.max_iterations,
            trace_id=args.trace_id,
            session_id=args.session_id,
        ),
        config=cfg,
    )
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return 0

    print(f"terminal_reason: {result.terminal_reason}")
    print(f"confidence: {result.confidence}")
    if result.trace_metadata:
        print(f"trace_metadata: {json.dumps(result.trace_metadata, sort_keys=True)}")
    for label, values in (
        ("claims", result.claims),
        ("objections", result.objections),
        ("evidence", result.evidence),
        ("citations", result.citations),
    ):
        print(f"{label}: {len(values)}")
        for value in values:
            print(f"  - {value}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    """Serve the read-only snapshot viewer (FR10 trend in the browser)."""
    try:
        import uvicorn

        from milcah.web import create_app
    except ImportError as exc:
        print(f"error: the viewer needs the 'web' extra ({exc}). "
              "Install with: pip install milcah[web]")
        return 1
    store, where = _open_store(args)
    print(f"Milcah snapshot viewer on http://{args.host}:{args.port} — store: {where}")
    try:
        uvicorn.run(create_app(store, store_label=str(where)),
                    host=args.host, port=args.port, log_level="warning")
    finally:
        # uvicorn.run blocks until shutdown; the CLI opened this store, so the
        # CLI closes it — including on Ctrl-C, which is how serve usually ends.
        _close_store(store)
    return 0


def _cmd_consult(args: argparse.Namespace) -> int:
    from milcah.consult import consult, validate_consult_result
    from milcah.routes import ClaudeCliRoute

    raw = sys.stdin.read() if args.request == "-" else Path(args.request).read_text(encoding="utf-8")
    request = json.loads(raw)
    route = ClaudeCliRoute(args.claude_model) if args.claude_model else None
    result = consult(request, route)
    if isinstance(request, dict) and result["stop"]["reason"] != "invalid_request":
        result["validation_errors"] = validate_consult_result(result, request)
    if route is not None and args.record:
        Path(args.record).write_text(json.dumps(route.calls, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if not result.get("validation_errors") else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="milcah", description=PURPOSE)
    parser.add_argument("--version", action="version", version=f"milcah {__version__}")
    sub = parser.add_subparsers(dest="command")

    for name, handler, help_text in (
        ("ingest", _cmd_ingest, "Normalise an input into a segmented framework (FR1)."),
        ("extract", _cmd_extract, "Extract typed reasoning units from an input (FR1+FR2)."),
        ("ontology", _cmd_ontology, "Build the worldview ontology tree from an input (FR3)."),
        ("reason", _cmd_reason, "Recursively pressure-test the ontology nodes (FR4)."),
        ("challenge", _cmd_challenge, "Generate objections + counter-frameworks (FR5)."),
        ("fallacy", _cmd_fallacy, "Analyse reasoning steps for logical fallacies (FR6)."),
        ("rounds", _cmd_rounds, "Run coherence rounds (reason + challenge) to convergence (FR11)."),
        ("orchestrate", _cmd_orchestrate, "Role-based multi-LLM orchestration over Hoglah (ADR-001)."),
        ("metrics", _cmd_metrics, "Compute structural coherence metrics (FR7/FR9)."),
        ("history", _cmd_history, "Show a framework's coherence trend over saved snapshots (FR10)."),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("source", help="Path to the input file, or '-' for stdin.")
        p.add_argument(
            "--source-type",
            choices=[t.value for t in SourceType],
            default=None,
            help="Override the inferred source type.",
        )
        p.add_argument("--title", default=None, help="Override the framework title.")
        p.add_argument("--json", action="store_true", help="Emit JSON.")
        p.set_defaults(func=handler)
        if name == "reason":
            p.add_argument("--max-depth", type=int, default=1, help="recursion depth threshold (FR11).")
            p.add_argument("--max-nodes", type=int, default=12, help="generated-node budget (FR11).")
        if name == "fallacy":
            p.add_argument("--max-steps", type=int, default=20, help="max reasoning steps to evaluate (FR6).")
        if name == "metrics":
            p.add_argument(
                "--with-fallacies",
                action="store_true",
                help="run fallacy analysis (FR6) and fold located fallacies into the metrics.",
            )
            p.add_argument("--save", action="store_true", help="persist a timestamped snapshot (FR10).")
        if name in ("metrics", "history"):
            p.add_argument("--store", choices=["json", "mongo"], default="json",
                           help="snapshot backend: 'json' (files) or 'mongo' (shared family DB).")
            p.add_argument("--store-dir", default=DEFAULT_STORE_DIR,
                           help="snapshot directory for --store json (FR10).")
            p.add_argument("--mongo-uri", default="mongodb://localhost:27017",
                           help="MongoDB URI for --store mongo.")
            p.add_argument("--mongo-db", default="milcah_dev",
                           help="MongoDB database for --store mongo.")
        if name == "rounds":
            p.add_argument("--max-rounds", type=int, default=3, help="recursion threshold: max rounds (FR11).")
            p.add_argument("--node-budget", type=int, default=30, help="total generated-node budget (FR11).")
            p.add_argument("--per-round-nodes", type=int, default=10, help="node budget per round.")
        if name == "orchestrate":
            for role in ("proposer", "challenger", "fallacy", "synthesis"):
                p.add_argument(f"--{role}-model", default=None,
                               help=f"model for the {role} role (ADR-001); default --model. "
                               "Assign diverse models to limit localised corpus bias.")
            p.add_argument("--auto-models", action="store_true",
                           help="auto-assign DISTINCT models per role from Hoglah's available "
                           "models (ADR-001 bias reduction); any --*-model still pins that role.")
            p.add_argument("--max-depth", type=int, default=1, help="proposer recursion depth (FR4/FR11).")
            p.add_argument("--max-nodes", type=int, default=12, help="proposer generated-node budget (FR11).")
            p.add_argument("--max-claims", type=int, default=8, help="challenger: max claims to contest (FR5).")
            p.add_argument("--max-steps", type=int, default=20, help="fallacy: max steps to evaluate (FR6).")
        if name in ("extract", "ontology", "reason", "challenge", "fallacy", "rounds", "orchestrate", "metrics"):
            p.add_argument(
                "--extractor",
                choices=["rule", "hoglah"],
                default="rule",
                help="rule = deterministic baseline; hoglah = LLM via Hoglah/Ollama.",
            )
            p.add_argument("--model", default=None, help="Model for --extractor hoglah.")
            p.add_argument(
                "--transport",
                choices=["store", "kafka", "rabbitmq", "redis"],
                default="store",
                help="Hoglah submission transport for --extractor hoglah.",
            )
            p.add_argument("--hoglah-db", default=None, help="Hoglah SQLite db (store transport).")
            p.add_argument("--timeout", type=float, default=180.0, help="Per-job timeout (s).")
            if name in ("reason", "challenge", "rounds", "orchestrate"):
                p.add_argument("--web-search", action="store_true", help="ground recursive/challenge prompts with bounded web research")
                p.add_argument("--web-search-url", default="http://localhost:8080", help="SearxNG base URL")
                p.add_argument("--web-timeout", type=float, default=12.0, help="web request timeout (s)")
                p.add_argument("--web-max-results", type=int, default=5, help="maximum search results per derived query")
                p.add_argument("--web-max-pages", type=int, default=2, help="maximum result pages fetched per derived query")
                p.add_argument("--web-allow-private-search-endpoint", action="store_true", help="allow a private/local SearxNG endpoint; fetched pages remain public-only")
            p.add_argument(
                "--per-segment",
                action="store_true",
                help="hoglah: one extraction job per segment (provenance + long-framework safe).",
            )
            p.add_argument(
                "--models",
                default=None,
                help="hoglah: comma-separated models for multi-LLM extraction "
                "(extract with each, then reconcile by agreement).",
            )
            p.add_argument(
                "--reconcile",
                choices=["text", "semantic"],
                default="text",
                help="multi-LLM: 'text' (exact) or 'semantic' (merge by meaning via embeddings).",
            )
            p.add_argument(
                "--embedding-model",
                default=None,
                help="semantic reconcile: Ollama embedding model (default bge-m3:latest).",
            )
            p.add_argument(
                "--similarity",
                type=float,
                default=0.82,
                help="semantic reconcile: cosine threshold for merging units (default 0.82).",
            )
        if name in ("ontology", "metrics"):
            p.add_argument(
                "--placement",
                choices=["structural", "llm", "mahalath"],
                default="structural",
                help="placement: 'structural' (deterministic scaffold), 'llm' (a model "
                "assigns placement via Hoglah), or 'mahalath' (delegate ontology debate "
                "to Mahalath — polysemy/staleness expose fractures).",
            )
            p.add_argument("--mahalath-uri", default="mongodb://localhost:27017",
                           help="Mahalath MongoDB URI for --placement mahalath.")
            p.add_argument("--mahalath-db", default="mahalath_dev",
                           help="Mahalath database for --placement mahalath.")

    # serve has no `source` argument, so it sits outside the shared loop above.
    p_serve = sub.add_parser("serve", help="Serve the read-only snapshot viewer (FR10 in the browser).")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind address (keep local; no auth).")
    p_serve.add_argument("--port", type=int, default=8791, help="Port for the viewer.")
    p_serve.add_argument("--store", choices=["json", "mongo"], default="json",
                         help="snapshot backend: 'json' (files) or 'mongo' (shared family DB).")
    p_serve.add_argument("--store-dir", default=DEFAULT_STORE_DIR,
                         help="snapshot directory for --store json (FR10).")
    p_serve.add_argument("--mongo-uri", default="mongodb://localhost:27017",
                         help="MongoDB URI for --store mongo.")
    p_serve.add_argument("--mongo-db", default="milcah_dev",
                         help="MongoDB database for --store mongo.")
    p_serve.set_defaults(func=_cmd_serve)

    p_consult = sub.add_parser(
        "consult",
        help="Scrutinise a proposition group (milcah.consult/1): grounded relations, dissonance, "
             "unknowns; evidence only, never adoption.",
    )
    p_consult.add_argument("request", help="Request JSON file, or '-' for stdin.")
    p_consult.add_argument("--claude-model", default=None,
                           help="Opt-in route: run the one model call through the already-authorised headless "
                                "Claude Code CLI with this model. Without a route the result stops with "
                                "provider_unavailable.")
    p_consult.add_argument("--record", default=None, help="Also write the raw model I/O for each call to this file.")
    p_consult.set_defaults(func=_cmd_consult)

    p_specialist = sub.add_parser(
        "specialist",
        help="Run the public coherence_check specialist contract (Tirzah <-> Milcah).",
    )
    p_specialist.add_argument("query", help="Claim/framework question to pressure-test.")
    p_specialist.add_argument("--mode", choices=["coherence", "research"], default="coherence")
    p_specialist.add_argument("--max-iterations", type=int, default=3, help="specialist recursion upper bound.")
    p_specialist.add_argument("--trace-id", default=None, help="caller trace identifier.")
    p_specialist.add_argument("--session-id", default=None, help="caller session identifier.")
    ctx = p_specialist.add_mutually_exclusive_group()
    ctx.add_argument("--context", default="", help="Framework text to analyse.")
    ctx.add_argument("--context-file", default=None, help="Framework file to analyse, or '-' for stdin.")
    p_specialist.add_argument("--json", action="store_true", help="Emit the SpecialistResult contract JSON.")
    p_specialist.add_argument(
        "--extractor",
        choices=["rule", "hoglah"],
        default="rule",
        help="rule = deterministic baseline (default); hoglah = LLM unit extraction via Hoglah.",
    )
    p_specialist.add_argument("--model", default=None, help="Default model for Milcah roles.")
    p_specialist.add_argument(
        "--transport",
        choices=["store", "kafka", "rabbitmq", "redis"],
        default="store",
        help="Hoglah submission transport for LLM-backed roles.",
    )
    p_specialist.add_argument("--hoglah-db", default=None, help="Hoglah SQLite db (store transport).")
    p_specialist.add_argument("--timeout", type=float, default=180.0, help="Per-job timeout (s).")
    p_specialist.add_argument("--max-depth", type=int, default=1, help="proposer recursion depth (FR4/FR11).")
    p_specialist.add_argument("--max-nodes", type=int, default=12, help="proposer generated-node budget (FR11).")
    p_specialist.add_argument("--max-claims", type=int, default=8, help="challenger: max claims to contest (FR5).")
    p_specialist.add_argument("--max-steps", type=int, default=20, help="fallacy: max steps to evaluate (FR6).")
    p_specialist.add_argument("--web-search", action="store_true", help="ground recursive/challenge prompts with bounded web research")
    p_specialist.add_argument("--web-search-url", default="http://localhost:8080", help="SearxNG base URL")
    p_specialist.add_argument("--web-timeout", type=float, default=12.0, help="web request timeout (s)")
    p_specialist.add_argument("--web-max-results", type=int, default=5, help="maximum search results per derived query")
    p_specialist.add_argument("--web-max-pages", type=int, default=2, help="maximum result pages fetched per derived query")
    p_specialist.add_argument("--web-allow-private-search-endpoint", action="store_true", help="allow a private/local SearxNG endpoint; fetched pages remain public-only")
    p_specialist.set_defaults(func=_cmd_specialist)

    args = parser.parse_args(argv)

    if getattr(args, "func", None) is not None:
        return args.func(args)

    # No subcommand — point to the design.
    print(PURPOSE)
    print(
        "Status: v0.2. Built: ingest, extract, ontology, reason, challenge, "
        "fallacy, rounds, orchestrate, metrics, and history. See docs/architecture.md."
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
