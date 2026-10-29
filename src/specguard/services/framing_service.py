"""Cold-start framing: turn a one-line idea into a grounded, triage-ready TaskFrame."""

import logging
from collections.abc import Sequence

from specguard.domain.conventions import is_code, is_contract, is_state
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.framing import CandidateFile, TaskFrame
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.system_ports import RepoScannerPort
from specguard.services.keywords import extract_keywords, slugify
from specguard.services.ranking import score_file, top_candidates
from specguard.services.triage import AGENT_INSTRUCTION, build_triage

logger = logging.getLogger(__name__)

DEFAULT_MAX_CANDIDATES = 5


class FramingService:
    """Grounds rough ideas in the codebase deterministically; no LLM is involved."""

    def __init__(self, scanner: RepoScannerPort, repo: SpecRepositoryPort) -> None:
        """Create the service.

        Args:
            scanner: Lists the project's files.
            repo: Reads source files to find symbol definitions.
        """
        self._scanner = scanner
        self._repo = repo

    def frame(self, raw_idea: str, max_candidates: int = DEFAULT_MAX_CANDIDATES) -> TaskFrame:
        """Frame raw_idea: keywords, slug, top candidate files and the 3-question triage.

        Raises:
            SpecValidationError: The idea is blank or max_candidates is below 1.
        """
        idea = raw_idea.strip()
        if not idea or max_candidates < 1:
            msg = "Describe the idea in a few words, and ask for at least one candidate."
            raise SpecValidationError(msg)
        keywords = extract_keywords(idea)
        slug = slugify(keywords)
        candidates = self._ground(keywords, max_candidates)
        logger.info("Framed '%s' -> %s with %d candidate(s)", idea, slug, len(candidates))
        return TaskFrame(
            raw_idea=idea,
            slug=slug,
            keywords=keywords,
            candidates=candidates,
            triage_template=build_triage(candidates, slug),
            agent_instruction=AGENT_INSTRUCTION,
        )

    def _ground(self, keywords: Sequence[str], limit: int) -> tuple[CandidateFile, ...]:
        """Score every eligible file; skip the scan entirely when there is nothing to match."""
        if not keywords:
            return ()
        paths = (
            p for p in self._scanner.list_tracked_files() if not (is_contract(p) or is_state(p))
        )
        scored = (score_file(p, self._source(p), keywords) for p in paths)
        return top_candidates((c for c in scored if c is not None), limit)

    def _source(self, path: str) -> str | None:
        """Read code files for symbol scanning; other files are scored by path only."""
        return self._repo.read_file(path) if is_code(path) else None
