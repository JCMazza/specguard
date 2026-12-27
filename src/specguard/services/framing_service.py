"""Cold-start framing: turn a one-line idea into a grounded, triage-ready TaskFrame."""

import logging
from collections.abc import Collection, Sequence

from specguard.domain.conventions import CONTRACT_PATTERNS, SPEC_DIR, is_contract, is_state
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.framing import CandidateFile, TaskFrame
from specguard.domain.ports import SourceReaderPort
from specguard.domain.system_ports import RepoScannerPort
from specguard.services.check_command import CheckCommand, choose_check_command
from specguard.services.keywords import extract_keywords, split_identifier
from specguard.services.matching import KeywordIndex
from specguard.services.ranking import read_budget, score_file, top_candidates
from specguard.services.slugs import free_slug, slugify
from specguard.services.symbols import symbol_tokens
from specguard.services.triage import AGENT_INSTRUCTION, build_triage
from specguard.services.typed_text import require_utf8

logger = logging.getLogger(__name__)

DEFAULT_MAX_CANDIDATES = 5
# Symbol scans read whole files; beyond this many code files, read the best path matches.
MAX_SOURCE_FILES = 5000
# Larger files (generated or vendored code) are scored by path only.
MAX_SOURCE_BYTES = 500_000


class FramingService:
    """Grounds rough ideas in the codebase deterministically; no LLM is involved."""

    def __init__(
        self,
        scanner: RepoScannerPort,
        reader: SourceReaderPort,
        max_source_files: int = MAX_SOURCE_FILES,
    ) -> None:
        """Create the service.

        Args:
            scanner: Lists the project's files.
            reader: Reads source files to find symbol definitions.
            max_source_files: Most code files read per frame (every path is still scored).
        """
        self._scanner = scanner
        self._reader = reader
        self._max_source_files = max_source_files

    def frame(self, raw_idea: str, max_candidates: int = DEFAULT_MAX_CANDIDATES) -> TaskFrame:
        """Frame raw_idea: keywords, slug, top candidate files and the 3-question triage.

        Raises:
            SpecValidationError: The idea is blank or not UTF-8, or max_candidates is below 1.
        """
        idea = raw_idea.strip()
        if not idea or max_candidates < 1:
            msg = "Describe the idea in a few words, and ask for at least one candidate."
            raise SpecValidationError(msg)
        require_utf8(idea, "The idea")
        index = KeywordIndex.of(extract_keywords(idea))
        topic = slugify(index.words)
        slug = free_slug(topic, self._spec_exists)
        candidates = self._ground(index, max_candidates)
        logger.info("Framed %d-char idea -> %s (%d candidates)", len(idea), slug, len(candidates))
        logger.debug("Idea framed: %r", idea)
        return TaskFrame(
            raw_idea=idea,
            slug=slug,
            keywords=index.words,
            candidates=candidates,
            triage_template=build_triage(candidates, topic),
            agent_instruction=AGENT_INSTRUCTION,
        )

    def _spec_exists(self, spec_id: str) -> bool:
        """Tell whether a spec file for spec_id exists, tracked by git or not.

        Probing the reader, not the scanner's listing, also sees ignored and unscanned
        files, and needs no scan when the idea has no keywords.
        """
        names = (pattern.replace("*", spec_id) for pattern in CONTRACT_PATTERNS)
        return any(self._reader.read_file(f"{SPEC_DIR}/{name}") is not None for name in names)

    def _ground(self, index: KeywordIndex, limit: int) -> tuple[CandidateFile, ...]:
        """Score every eligible file; skip the scan entirely when there is nothing to match."""
        if not index.words:
            return ()
        files = (p for p in self._scanner.list_files() if not (is_contract(p) or is_state(p)))
        in_path = {path: index.hits(split_identifier(path)) for path in files}
        readable = read_budget(in_path, self._max_source_files)
        scored = (
            score_file(path, hits, self._symbol_hits(path, index, readable), index.words)
            for path, hits in in_path.items()
        )
        return top_candidates((c for c in scored if c is not None), limit)

    def _symbol_hits(
        self, path: str, index: KeywordIndex, readable: Collection[str]
    ) -> Collection[str]:
        """Return the keywords among the symbols path defines; none if unread or too large."""
        if path not in readable:
            return ()
        source = self._reader.read_source(path, MAX_SOURCE_BYTES)
        return index.hits(symbol_tokens(path, source or ""))

    def check_command(self, given: str | None, touches: Sequence[str]) -> CheckCommand:
        """Settle a new spec's check command: the one given, else the one its files call for.

        Raises:
            SpecValidationError: None was given, and the files call for none or for several.
        """
        return choose_check_command(self._scanner, given, touches)
