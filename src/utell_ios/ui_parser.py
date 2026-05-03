"""Pure functions for parsing iOS UI accessibility tree XML."""

from __future__ import annotations

import re


def find_screens(source_xml: str) -> list[str]:
    """Extract screen identifiers from the UI tree.

    Matches patterns like ``screen.Home`` and returns a sorted unique list
    of the identifier portion after the dot.
    """
    return sorted(set(re.findall(r"screen\.([A-Za-z0-9_]+)", source_xml)))


def find_semantic_ids(source_xml: str) -> list[tuple[str, str]]:
    """Extract all accessibility identifier and name attribute values from the XML.

    Each match captures one group from ``identifier="..."`` *or* ``name="..."``,
    so each tuple has exactly one non-empty element.  Returns a sorted unique
    list of ``(match_group1, match_group2)`` tuples where one element of each
    tuple may be empty.
    """
    raw = re.findall(r'identifier="([^"]+)"|name="([^"]+)"', source_xml)
    return sorted(set(raw))


def element_exists(source_xml: str, identifier: str) -> bool:
    """Check whether an element with the given identifier exists in the XML."""
    return identifier in source_xml


def get_element_bounds(source_xml: str, identifier: str) -> tuple[int, int] | None:
    """Compute the center coordinates of an element identified by *identifier*.

    Parses the ``rect`` attribute surrounding the element and returns
    ``(x + width // 2, y + height // 2)``.  Returns ``None`` if the
    element is not found or has no parseable rect.
    """
    escaped = re.escape(identifier)
    pattern = (
        rf'<.*?identifier="{escaped}".*?'
        rf'rect="\{{x=(\d+).*?y=(\d+).*?width=(\d+).*?height=(\d+)\}}"'
    )
    match = re.search(pattern, source_xml, re.DOTALL)
    if not match:
        return None
    x, y, w, h = (
        int(match.group(1)),
        int(match.group(2)),
        int(match.group(3)),
        int(match.group(4)),
    )
    return (x + w // 2, y + h // 2)
