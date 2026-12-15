import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .agent import VARIANTS, run
from .media import MEDIA_SUFFIXES, is_youtube_url
from .model import Ollama, OpenAIResponses
from .transcript import transcribe
from .workflow import run_workflow


def main():
    parser = argparse.ArgumentParser(description="Local lecture notes: transcribe, run agent, evaluate.")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="End-to-end interactive multimodal notes workflow")
    create.add_argument("inputs", nargs="+", help="Lecture media/YouTube URL and optional resources")
    create.add_argument("--output", type=Path, required=True)
    create.add_argument("--task", default="Create detailed English study notes.")
    create.add_argument("--transcript", type=Path, help="Reuse a timestamped transcript")
    create.add_argument("--research", choices=["ask", "yes", "no"], default="ask")
    create.add_argument("--non-interactive", action="store_true")
    create.add_argument("--asr-model", default="small")
    create.add_argument("--captions", choices=["auto", "yes", "no"], default="auto",
                        help="Prefer, require, or disable YouTube captions before local ASR")
    create.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    create.add_argument("--provider", choices=["ollama", "openai"], default="ollama")
    create.add_argument("--model", help="Model name. Defaults to qwen3-vl:8b-instruct for Ollama")
    create.add_argument("--api-base", default="https://api.openai.com/v1",
                        help="Responses API base URL for --provider openai")
    create.add_argument("--api-key-env", default="OPENAI_API_KEY",
                        help="Environment variable containing the API key")
    create.add_argument("--timeout", type=float, default=600)
    create.add_argument("--context-window", type=int, default=65536)
    create.add_argument("--start", type=float, default=0)
    create.add_argument("--end", type=float)
    create.add_argument("--quality", choices=["fast", "balanced", "thorough"],
                        default="balanced", help="Video sampling and visual-analysis depth")
    create.add_argument("--frame-interval", type=int,
                        help="Override the quality profile's frame sampling interval")
    create.add_argument("--resume", action="store_true",
                        help="Reuse saved evidence and retry final composition")
    prep = sub.add_parser("transcribe", help="Local ASR to reusable timestamped JSON")
    prep.add_argument("media", type=Path)
    prep.add_argument("--output", type=Path, required=True)
    prep.add_argument("--asr-model", default="small.en")
    prep.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    prep.add_argument("--start", type=float, default=0)
    prep.add_argument("--end", type=float)
    agent = sub.add_parser("run", help="Model-controlled notes agent (or one-call baseline)")
    source = agent.add_mutually_exclusive_group(required=True)
    source.add_argument("--transcript", type=Path)
    source.add_argument("--media", type=Path)
    agent.add_argument("--task", required=True)
    agent.add_argument("--output", type=Path, required=True)
    agent.add_argument("--start", type=float, default=0)
    agent.add_argument("--end", type=float)
    agent.add_argument("--context", type=Path, help="Optional UTF-8 glossary/context (.txt/.md)")
    agent.add_argument("--max-steps", type=int, default=10)
    choice = agent.add_mutually_exclusive_group()
    choice.add_argument("--variant", choices=VARIANTS, default="m2_loop")
    choice.add_argument("--baseline", action="store_true", help="Deprecated alias for --variant one_call_baseline")
    agent.add_argument("--asr-model", default="small.en")
    agent.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    agent.add_argument("--model", default="qwen3:4b")
    agent.add_argument("--timeout", type=float, default=180, help="Model HTTP timeout in seconds")
    evaluate = sub.add_parser("eval", help="Frozen tasks: agent + baseline + metrics")
    evaluate.add_argument("--sample", type=Path, default=Path("eval/tasks.json"))
    evaluate.add_argument("--output", type=Path, required=True)
    evaluate.add_argument("--model", default="qwen3:4b")
    evaluate.add_argument("--variants", nargs="+", choices=VARIANTS,
                          default=list(VARIANTS), help="Variants to compare")
    evaluate.add_argument("--key-claims", type=Path,
                          help="Key-claim labels (default: key_claims.json beside the sample)")
    evaluate.add_argument("--timeout", type=float, default=180, help="Model HTTP timeout in seconds")
    evaluate.add_argument("--limit", type=int)
    evaluate.add_argument("--judge", action="store_true", help="Also run a local, fallible grounding/quality judge")
    evaluate.add_argument("--resume", action="store_true", help="Resume a matching interrupted evaluation; preserve partial traces")
    pilot = sub.add_parser("eval-pilot", help="Evaluate one full-lecture notes file")
    pilot.add_argument("--notes", type=Path, required=True)
    pilot.add_argument("--output", type=Path, required=True)
    pilot.add_argument("--key-claims", type=Path, default=Path("eval/key_claims.json"))
    pilot.add_argument("--visual-claims", type=Path, default=Path("eval/pilot_l1/visual_claims.json"))
    pilot.add_argument("--additional-claims", type=Path, default=Path("eval/pilot_l1/additional_claims.json"))
    pilot.add_argument("--human-review", type=Path, default=Path("eval/pilot_l1/human_review.json"))
    args = parser.parse_args()
    try:
        if args.command == "create":
            profiles = {
                "fast": {"interval": 90, "max_gap": 300, "batch": 10},
                "balanced": {"interval": 45, "max_gap": 180, "batch": 8},
                "thorough": {"interval": 20, "max_gap": 120, "batch": 6},
            }
            profile = profiles[args.quality]
            frame_interval = args.frame_interval or profile["interval"]
            if args.timeout <= 0 or frame_interval < 5 or args.context_window < 16384:
                parser.error("--timeout must be positive, --frame-interval at least 5, and --context-window at least 16384")
            inputs = list(args.inputs)
            has_media = any(is_youtube_url(value) or Path(value).suffix.casefold() in MEDIA_SUFFIXES
                            for value in inputs)
            if not has_media and not args.non_interactive:
                while input("You supplied reading material without a recording. Is this everything? [Y/n] ").strip().casefold() in {"n", "no"}:
                    added = input("Add another file path or URL: ").strip()
                    if added:
                        inputs.append(added)
            if args.non_interactive and args.research == "ask":
                parser.error("Use --research yes or --research no with --non-interactive")

            def ask_research(plan):
                if plan.get("needed"):
                    print("The agent recommends a small web search. " + plan["reason"])
                else:
                    print(
                        "The agent considers the supplied material sufficient. "
                        + plan["reason"]
                    )
                if plan.get("queries"):
                    print("Possible searches")
                    for query in plan["queries"]:
                        print("- " + query)
                answer = input("Allow the agent to find additional useful facts? [y/N] ")
                return answer.strip().casefold() in {"y", "yes"}

            def report_progress(message):
                print(f"[lecture-notes] {message}", file=sys.stderr, flush=True)

            if args.provider == "openai":
                if not args.model:
                    parser.error("--provider openai requires an explicit --model")
                api_key = os.environ.get(args.api_key_env)
                if not api_key:
                    parser.error(f"Environment variable {args.api_key_env} is not set")
                notes_model = OpenAIResponses(args.model, api_key, args.api_base,
                                              args.timeout, args.context_window)
            else:
                notes_model = Ollama(args.model or "qwen3-vl:8b-instruct",
                                     timeout=args.timeout, num_ctx=args.context_window)

            stats = run_workflow(inputs, args.output,
                                 notes_model,
                                 args.task, args.asr_model, args.device, args.transcript,
                                 args.research, None if args.non_interactive else ask_research,
                                 args.start, args.end, frame_interval, args.resume,
                                 profile["max_gap"], profile["batch"], report_progress,
                                 caption_policy=args.captions)
            print(json.dumps(stats, indent=2))
            if stats["status"] != "finished":
                sys.exit(2)
        elif args.command == "transcribe":
            transcribe(args.media, args.output, args.asr_model, args.device, args.start, args.end)
        elif args.command == "run":
            if not 1 <= args.max_steps <= 30:
                parser.error("--max-steps must be between 1 and 30")
            transcript = args.transcript
            if args.media:
                transcript = args.output.with_suffix(".transcript.json")
                # ASR preparation is deterministic; the notes loop is model-controlled.
                transcribe(args.media, transcript, args.asr_model, args.device, args.start, args.end)
            context = args.context.read_text(encoding="utf-8") if args.context else ""
            if len(context) > 12000:
                parser.error("Context exceeds 12000 characters; supply a concise glossary.")
            if args.timeout <= 0:
                parser.error("--timeout must be positive")
            variant = "one_call_baseline" if args.baseline else args.variant
            stats = run(transcript, args.task, args.output, Ollama(args.model, timeout=args.timeout),
                        args.start, args.end, context, args.max_steps, variant=variant)
            print(json.dumps(stats, indent=2))
            if stats["status"] != "finished":
                sys.exit(2)
        elif args.command == "eval":
            from .evaluation import evaluate
            if args.timeout <= 0:
                parser.error("--timeout must be positive")
            evaluate(args.sample, args.output, Ollama(args.model, timeout=args.timeout),
                     args.limit, args.judge, args.resume, args.variants, args.key_claims)
        else:
            from .pilot_evaluation import evaluate_pilot
            result = evaluate_pilot(args.notes, args.output, args.key_claims,
                                    args.visual_claims, args.additional_claims,
                                    args.human_review)
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ValueError, OSError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
