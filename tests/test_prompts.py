"""Tests for prompts.py — PROMPT_SNIPPETS structural + integration invariants.

prompts.py is a pure module-level constant (the Reference-tab snippet catalog),
so these tests validate its *shape* and a few *content invariants* tied to the
tokensave v6.3.0 integration sync: the renamed tool must not reappear, each new
v6.3 tool must have a covering snippet, and the integration-audit snippet must
no longer point STEP 1 at the wrong tool. No Tk, no fixtures — pure data checks.
"""
import re
import pytest

from prompts import PROMPT_SNIPPETS


# ── Structural invariants ─────────────────────────────────────────────────────

def test_snippets_is_nonempty_list():
    assert isinstance(PROMPT_SNIPPETS, list)
    assert len(PROMPT_SNIPPETS) >= 20      # floor — catches accidental truncation


def test_every_snippet_is_a_2tuple_of_nonempty_strings():
    for item in PROMPT_SNIPPETS:
        assert isinstance(item, tuple) and len(item) == 2, f"not a 2-tuple: {item!r}"
        title, body = item
        assert isinstance(title, str) and title.strip(), f"bad title: {item!r}"
        assert isinstance(body, str) and len(body.strip()) > 20, f"thin body: {title!r}"


def test_titles_are_unique():
    titles = [t for t, _ in PROMPT_SNIPPETS]
    dupes = sorted({t for t in titles if titles.count(t) > 1})
    assert not dupes, f"duplicate titles: {dupes}"


def test_every_title_has_emoji_prefix():
    # Convention: each title starts with an emoji (non-ASCII) prefix + label.
    for title, _ in PROMPT_SNIPPETS:
        first = title.lstrip()[0]
        assert ord(first) > 127, f"title lacks emoji prefix: {title!r}"


def test_placeholders_are_balanced_double_brackets():
    # Placeholder syntax is [[token]]; single [brackets] are reserved for markdown.
    for title, body in PROMPT_SNIPPETS:
        assert body.count("[[") == body.count("]]"), \
            f"unbalanced [[ ]] in snippet {title!r}"


def test_no_unclosed_placeholder():
    for title, body in PROMPT_SNIPPETS:
        for m in re.finditer(r"\[\[", body):
            assert "]]" in body[m.start():], f"unclosed [[ in {title!r}"


# ── Integration-sync regression invariants (tokensave v6.3.0) ────────────────

def _all_bodies() -> str:
    return "\n".join(b for _, b in PROMPT_SNIPPETS)


def test_renamed_tool_outline_is_gone():
    # tokensave_outline → tokensave_entities (v6.2.0). The old name must not
    # appear anywhere — even as a descriptive mention.
    assert "tokensave_outline" not in _all_bodies()


@pytest.mark.parametrize("tool", [
    "tokensave_entities",
    "tokensave_blame",
    "tokensave_log",
    "tokensave_diff",
    "tokensave_dependencies",
    "tokensave_test_coverage",
    "tokensave_annotations",
])
def test_new_v63_tool_has_a_snippet(tool):
    # Word-boundary match so tokensave_diff does NOT match tokensave_diff_context.
    assert re.search(rf"\b{re.escape(tool)}\b", _all_bodies()), \
        f"no snippet references {tool}"


@pytest.mark.parametrize("tool", [
    "tokensave_ambiguous_calls",
])
def test_new_v710_tool_has_a_snippet(tool):
    assert re.search(rf"\b{re.escape(tool)}\b", _all_bodies()), \
        f"no snippet references {tool}"


def test_ambiguous_calls_snippet_teaches_the_branch_not_just_the_name():
    """The v7.10 tool is only useful as a conditional.

    A bare mention would leave the model with a 47th tool name and no rule
    for when to reach for it. The snippet has to state the branch that
    makes it matter: no callers does NOT imply dead, because a scoring tie
    now suppresses the edge entirely.
    """
    snippet = next(
        (b for t, b in PROMPT_SNIPPETS if "tokensave_ambiguous_calls" in b),
        None)
    assert snippet is not None
    low = snippet.lower()
    # names the competing conclusion it exists to prevent
    assert "dead" in low
    # tells the reader an edge is missing rather than the symbol unused
    assert "tie" in low or "candidates" in low
    # pairs with the callers check rather than replacing it
    assert "tokensave_callers" in snippet


def test_tokensave_diff_is_standalone_not_just_diff_context():
    # Guards the word-boundary intent above: there must be a real `tokensave_diff`
    # token, not only occurrences of `tokensave_diff_context`.
    bodies = _all_bodies()
    standalone = re.findall(r"tokensave_diff(?!_context)", bodies)
    assert standalone, "tokensave_diff only appears as tokensave_diff_context"


def test_integration_audit_uses_release_notes_not_changelog_tool():
    # STEP 1 of the "Integration audit" snippet must NOT instruct calling
    # tokensave_changelog (which diffs the project, not tokensave's tools);
    # it should point at upstream release notes instead.
    audit = next((b for t, b in PROMPT_SNIPPETS if "Integration audit" in t), None)
    assert audit is not None, "Integration audit snippet not found"
    assert "gh release view" in audit
    assert "Call tokensave_changelog" not in audit
    assert "tokensave-dev/tokensave-cli" in audit
    assert "aovestdipaperino/tokensave" not in audit


# ── tokensave 7.14: core toolset + tokensave_rename ──────────────────────────

def test_rename_preview_is_not_recommended_any_more():
    # 7.14.0 replaced it with tokensave_rename; the old name is only a hidden alias.
    assert "tokensave_rename_preview" not in _all_bodies()


@pytest.mark.parametrize("tool", [
    "tokensave_rename", "tokensave_more", "tokensave_body", "tokensave_read",
    "tokensave_constructors", "tokensave_field_sites",
    "tokensave_type_hierarchy", "tokensave_impls",
    "tokensave_signature_search", "tokensave_similar",
    "tokensave_simplify_scan", "tokensave_doc_coverage",
    "tokensave_port_status", "tokensave_port_order",
])
def test_v714_tool_has_a_snippet(tool):
    assert re.search(rf"\b{re.escape(tool)}\b", _all_bodies()), \
        f"no snippet references {tool}"


@pytest.mark.parametrize("tool", [
    "tokensave_search_batch",
    "tokensave_knowledge",
    "tokensave_create_file",
    "tokensave_vuln_reachability",
    "tokensave_dotnet",
])
def test_v717_to_v719_tool_has_a_snippet(tool):
    assert re.search(rf"\b{re.escape(tool)}\b", _all_bodies()), \
        f"no snippet references {tool}"


_CORE_TOOLS = {
    "tokensave_context", "tokensave_search", "tokensave_status",
    "tokensave_read", "tokensave_body", "tokensave_files",
    "tokensave_callers", "tokensave_callees", "tokensave_impact",
    "tokensave_str_replace", "tokensave_multi_str_replace", "tokensave_more",
}


def test_a_snippet_using_a_hidden_tool_says_how_to_get_it():
    # A model cannot call a tool it cannot see; the snippets added for 7.14's
    # non-core tools must carry the tokensave_more instruction.
    for title, body in PROMPT_SNIPPETS:
        if not re.search(r"Safe rename|Who builds|Type family|signature or"
                         r" similar|Pre-commit quality|Port progress|"
                         r"Call chain|Batch symbol|imported OKF|"
                         r"Create a file|Advisory reachability|C# strings", title):
            continue
        used = set(re.findall(r"\btokensave_[a-z_]+", body)) - _CORE_TOOLS
        if used:
            assert "tokensave_more" in body, f"{title!r} omits tokensave_more"
