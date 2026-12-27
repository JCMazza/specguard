"""Cold-start framing: turn a one-line idea into a grounded, triage-ready TaskFrame."""

import logging
from collections.abc import Collection, Sequence

from specguard.domain.conventions import CONTRACT_PATTERNS, SPEC_DIR, is_contract, is_state
from specguard.domain.framing import CandidateFile, TaskFrame
from specguard.domain.ports import SourceReaderPort
from specguard.domain.system_ports import RepoScannerPort
from specguard.services.check_command import CheckCommand, choose_check_command
from specguard.services.documentation import path_hits, topic_hits
from specguard.services.keywords import extract_keywords
from specguard.services.matching import KeywordIndex
from specguard.services.ranking import read_budget, score_file, top_candidates
from specguard.services.rough_idea import checked_idea
from specguard.services.slugs import free_slug, slugify
from specguard.services.symbols import symbol_tokens
from specguard.services.triage import AGENT_INSTRUCTION, build_triage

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
        idea = checked_idea(raw_idea, max_candidates)
        index = KeywordIndex.of(extract_keywords(idea))
        topic = slugify(index.words)
        slug = free_slug(topic, self._spec_exists)
        files = self._project_files(index)
        matches = self._matches(index, files)
        candidates = top_candidates(matches, max_candidates)
        logger.info("Framed %d-char idea -> %s (%d candidates)", len(idea), slug, len(candidates))
        logger.debug("Idea framed: %r", idea)
        return TaskFrame(
            raw_idea=idea,
            slug=slug,
            keywords=index.words,
            candidates=candidates,
            unlisted_matches=len(matches) - len(candidates),
            triage_template=build_triage(idea, topic, candidates, files),
            agent_instruction=AGENT_INSTRUCTION,
        )

    def _spec_exists(self, spec_id: str) -> bool:
        """Tell whether a spec file for spec_id exists, tracked by git or not.

        Probing the reader, not the scanner's listing, also sees ignored and unscanned
        files, and needs no scan when the idea has no keywords.
        """
        names = (pattern.replace("*", spec_id) for pattern in CONTRACT_PATTERNS)
        return any(self._reader.read_file(f"{SPEC_DIR}/{name}") is not None for name in names)

    def _project_files(self, index: KeywordIndex) -> tuple[str, ...]:
        """List the files work can go into; skip the scan when there is nothing to match."""
        if not index.words:
            return ()
        return tuple(p for p in self._scanner.list_files() if not (is_contract(p) or is_state(p)))

    def _matches(self, index: KeywordIndex, files: Sequence[str]) -> list[CandidateFile]:
        """Score every file and return the ones that match at least one keyword."""
        in_path = {path: path_hits(path, index) for path in files}
        readable = read_budget(in_path, self._max_source_files)
        scored = (
            score_file(path, hits, self._content_hits(path, index, readable), index.words)
            for path, hits in in_path.items()
        )
        return [candidate for candidate in scored if candidate is not None]

    def _content_hits(
        self, path: str, index: KeywordIndex, readable: Collection[str]
    ) -> Collection[str]:
        """Return the keywords in the symbols path defines, or in the topic of a page of prose."""
        if path not in readable:
            return topic_hits(path, index)
        source = self._reader.read_source(path, MAX_SOURCE_BYTES)
        return index.hits(symbol_tokens(path, source or ""))

    def check_command(self, given: str | None, touches: Sequence[str]) -> CheckCommand:
        """Settle a new spec's check command: the one given, else the one its files call for.

        Raises:
            SpecValidationError: None was given, and the files call for none or for several.
        """
        return choose_check_command(self._scanner, given, touches)
