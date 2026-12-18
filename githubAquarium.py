#!/usr/bin/env python3
"""Generate an animated SVG aquarium populated by a GitHub user's followers."""

from __future__ import annotations

import argparse
import html
import json
import os
import random
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Tuple

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

# Safe swimming bounds inside the 960x540 aquarium tank (x: 24..936, y: 64..516).
SWIM_X_MIN = 96.0
SWIM_X_MAX = 864.0
SWIM_Y_MIN = 152.0
SWIM_Y_MAX = 418.0

DEMO_FOLLOWERS = [
    "octocat",
    "ada_lovelace",
    "linus",
    "gracehopper",
    "turing",
    "margaret",
    "guido",
    "dennis",
    "ken_thompson",
    "barbara",
    "radia",
    "katherine",
    "iXenonN",
]


def _github_get_json(url: str, token: str | None = None) -> object:
    headers = {
        "User-Agent": "github-profile-aquarium",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_followers(
    username: str, max_fish: int, rng: random.Random
) -> Tuple[List[str], int]:
    """Fetch followers and total follower count from the GitHub REST API."""
    token = os.environ.get("GITHUB_TOKEN", "").strip() or None

    user_data = _github_get_json(
        f"https://api.github.com/users/{username}", token=token
    )
    if not isinstance(user_data, dict):
        raise ValueError(f"Unexpected GitHub user payload for '{username}'")

    total_count = int(user_data.get("followers", 0))
    logins: List[str] = []
    page = 1

    # Fetch enough pages to cover all followers (or up to 5 pages when sampling).
    max_pages = 5 if total_count > max_fish else 10
    while page <= max_pages:
        url = (
            f"https://api.github.com/users/{username}/followers"
            f"?per_page=100&page={page}"
        )
        batch = _github_get_json(url, token=token)
        if not isinstance(batch, list) or not batch:
            break
        for item in batch:
            if isinstance(item, dict) and "login" in item:
                logins.append(str(item["login"]))
        if len(batch) < 100:
            break
        if len(logins) >= max_fish and page >= 1 and total_count > 500:
            break
        page += 1

    if total_count < len(logins):
        total_count = len(logins)

    if len(logins) > max_fish:
        selected = rng.sample(logins, max_fish)
    else:
        selected = list(logins)

    return selected, total_count


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _clean_element_namespaces(elem: ET.Element) -> None:
    elem.tag = _strip_ns(elem.tag)
    new_attrib = {}
    for key, value in elem.attrib.items():
        clean_key = _strip_ns(key)
        new_attrib[clean_key] = value
    elem.attrib = new_attrib
    for child in elem:
        _clean_element_namespaces(child)


def load_fish_assets(fishes_dir: Path) -> List[Tuple[str, List[ET.Element]]]:
    """Load and parse all SVG fish templates from fishes_dir."""
    if not fishes_dir.is_dir():
        raise FileNotFoundError(f"Fishes directory not found: {fishes_dir}")

    assets: List[Tuple[str, List[ET.Element]]] = []
    for svg_path in sorted(fishes_dir.glob("*.svg")):
        tree = ET.parse(svg_path)
        root = tree.getroot()
        _clean_element_namespaces(root)
        children = list(root)
        if not children:
            continue
        assets.append((svg_path.stem, children))

    if not assets:
        raise RuntimeError(f"No valid SVG fish assets found in {fishes_dir}")

    return assets


def _clone_and_prepare_fish(
    children: List[ET.Element], rng: random.Random
) -> str:
    """Serialize a fish's inner SVG elements with tail-wag pivot & phase."""
    parts: List[str] = []
    wag_dur = rng.uniform(0.68, 1.05)
    wag_delay = -rng.uniform(0.0, wag_dur)

    for child in children:
        # Deep-copy via XML round-trip so the template stays immutable.
        clone = ET.fromstring(ET.tostring(child, encoding="unicode"))
        for node in clone.iter():
            if node.attrib.get("class") == "fish-tail":
                pivot_raw = node.attrib.pop("data-pivot", "").strip()
                style_bits: List[str] = []
                existing_style = node.attrib.get("style", "").strip()
                if existing_style:
                    style_bits.append(existing_style.rstrip(";"))
                if pivot_raw:
                    match = re.match(
                        r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$",
                        pivot_raw,
                    )
                    if match:
                        px, py = match.group(1), match.group(2)
                        style_bits.append(f"transform-origin: {px}px {py}px")
                style_bits.append(f"animation-duration: {wag_dur:.2f}s")
                style_bits.append(f"animation-delay: {wag_delay:.2f}s")
                node.attrib["style"] = "; ".join(style_bits) + ";"

        raw_xml = ET.tostring(clone, encoding="unicode")
        # Remove any accidental xmlns declaration inserted by ElementTree.
        raw_xml = re.sub(r'\s+xmlns="http://www\.w3\.org/2000/svg"', "", raw_xml)
        parts.append(raw_xml)

    return "\n              ".join(parts)


def _stratified_y_positions(count: int, rng: random.Random) -> List[float]:
    """Generate evenly distributed yet jittered vertical positions."""
    if count <= 0:
        return []
    if count == 1:
        return [rng.uniform(SWIM_Y_MIN + 40, SWIM_Y_MAX - 40)]

    band_height = (SWIM_Y_MAX - SWIM_Y_MIN) / count
    positions: List[float] = []
    for idx in range(count):
        low = SWIM_Y_MIN + idx * band_height
        high = low + band_height
        jitter_pad = band_height * 0.14
        positions.append(rng.uniform(low + jitter_pad, high - jitter_pad))

    rng.shuffle(positions)
    return positions


def _build_badge(username: str, total_followers: int, shown: int) -> str:
    label_word = "follower" if total_followers == 1 else "followers"
    if shown < total_followers:
        text = f"@{username}'s Aquarium  •  {shown}/{total_followers} {label_word}"
    else:
        text = f"@{username}'s Aquarium  •  {total_followers} {label_word}"

    escaped = html.escape(text)
    pill_w = max(210, int(len(text) * 6.9 + 34))
    pill_x = 924 - pill_w
    pill_y = 74

    return (
        f'<g transform="translate({pill_x}, {pill_y})">'
        f'<rect width="{pill_w}" height="26" rx="13" fill="#0B192C" '
        f'fill-opacity="0.72" stroke="#9CE5EE" stroke-opacity="0.4" stroke-width="1"/>'
        f'<circle cx="14" cy="13" r="3.6" fill="#4FD1DC"/>'
        f'<text x="{pill_w / 2 + 6:.1f}" y="13.5" '
        f'font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" '
        f'font-size="11" font-weight="600" fill="#E2E8F0" '
        f'text-anchor="middle" dominant-baseline="central">{escaped}</text>'
        f"</g>"
    )


def _build_empty_state() -> str:
    return (
        '<g transform="translate(480, 275)">'
        '<rect x="-165" y="-26" width="330" height="52" rx="14" '
        'fill="#0A2342" fill-opacity="0.72" stroke="#7EE8EE" stroke-opacity="0.35"/>'
        '<text x="0" y="0" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', '
        'Helvetica, Arial, sans-serif" font-size="14" font-weight="600" '
        'fill="#E0F9FC" text-anchor="middle" dominant-baseline="central">'
        "No followers swimming yet — be the first!"
        "</text></g>"
    )


def build_aquarium_svg(
    bg_svg: str,
    fish_assets: List[Tuple[str, List[ET.Element]]],
    followers: List[str],
    username: str,
    total_followers: int,
    rng: random.Random,
    show_badge: bool = True,
) -> str:
    """Assemble the complete animated SVG aquarium."""
    if "/* FISH_STYLES */" not in bg_svg or "<!-- FISH_LAYER -->" not in bg_svg:
        raise ValueError(
            "Background SVG template is missing required placeholders "
            "(/* FISH_STYLES */ and/or <!-- FISH_LAYER -->)."
        )

    count = len(followers)
    y_positions = _stratified_y_positions(count, rng)

    # Scale down slightly if there are many followers to keep the tank balanced.
    if count > 24:
        scale_min, scale_max = 0.56, 0.80
    elif count > 16:
        scale_min, scale_max = 0.64, 0.90
    else:
        scale_min, scale_max = 0.72, 1.02

    # Assign fish species in shuffled cycle so varieties feel diverse & lively.
    species_pool: List[Tuple[str, List[ET.Element]]] = []
    while len(species_pool) < count:
        shuffled = list(fish_assets)
        rng.shuffle(shuffled)
        species_pool.extend(shuffled)

    # Place initial t=0 coordinates with minimum spacing so fish don't pile up.
    placed_points: List[Tuple[float, float]] = []
    min_dx = 135.0 if count <= 18 else 96.0
    min_dy = 64.0 if count <= 18 else 48.0

    def _pick_initial_x(y_val: float, span_min: float, span_max: float) -> float:
        best_x = rng.uniform(span_min, span_max)
        best_score = -1.0
        for _ in range(40):
            cand_x = rng.uniform(span_min, span_max)
            min_clear = float("inf")
            collision = False
            for px, py in placed_points:
                dx = abs(cand_x - px)
                dy = abs(y_val - py)
                if dx < min_dx and dy < min_dy:
                    collision = True
                # Normalized elliptic distance for best fallback selection.
                dist = ((dx / min_dx) ** 2 + (dy / min_dy) ** 2) ** 0.5
                if dist < min_clear:
                    min_clear = dist
            if not collision:
                return cand_x
            if min_clear > best_score:
                best_score = min_clear
                best_x = cand_x
        return best_x

    def _ease_in_out_progress(target: float) -> float:
        """Invert CSS ease-in-out cubic-bezier(0.42, 0, 0.58, 1) via bisection."""
        target = max(0.0, min(1.0, target))
        lo, hi = 0.0, 1.0
        for _ in range(20):
            t = 0.5 * (lo + hi)
            mt = 1.0 - t
            bx = 3.0 * mt * mt * t * 0.42 + 3.0 * mt * t * t * 0.58 + t * t * t
            if bx < target:
                lo = t
            else:
                hi = t
        t = 0.5 * (lo + hi)
        mt = 1.0 - t
        return 3.0 * mt * t * t + t * t * t

    def _inv_ease_in_out(y_target: float) -> float:
        """Return CSS segment time u in [0,1] where ease-in-out equals y_target."""
        y_target = max(0.0, min(1.0, y_target))
        lo, hi = 0.0, 1.0
        for _ in range(20):
            u = 0.5 * (lo + hi)
            if _ease_in_out_progress(u) < y_target:
                lo = u
            else:
                hi = u
        return 0.5 * (lo + hi)

    fish_specs = []
    for idx, login in enumerate(followers):
        scale = rng.uniform(scale_min, scale_max)
        depth_norm = (scale - scale_min) / max(scale_max - scale_min, 1e-6)
        opacity = 0.88 + 0.12 * depth_norm

        y_val = y_positions[idx]
        x0 = _pick_initial_x(y_val, SWIM_X_MIN + 20.0, SWIM_X_MAX - 20.0)
        placed_points.append((x0, y_val))

        # Build a patrol range [x1, x2] guaranteed to contain x0 comfortably.
        patrol_w = rng.uniform(300.0, 680.0)
        max_span = SWIM_X_MAX - SWIM_X_MIN
        patrol_w = min(patrol_w, max_span)
        x1_min = max(SWIM_X_MIN, x0 - patrol_w)
        x1_max = min(SWIM_X_MAX - patrol_w, x0)
        if x1_min > x1_max:
            x1 = SWIM_X_MIN
            x2 = SWIM_X_MAX
        else:
            x1 = rng.uniform(x1_min, x1_max)
            x2 = x1 + patrol_w

        # Avoid spawning right at the exact edge turnaround (<4% or >96%).
        frac = (x0 - x1) / max(x2 - x1, 1e-6)
        if frac < 0.06:
            x1 = max(SWIM_X_MIN, x0 - 0.18 * (x2 - x1))
            frac = (x0 - x1) / max(x2 - x1, 1e-6)
        elif frac > 0.94:
            x2 = min(SWIM_X_MAX, x0 + 0.18 * (x2 - x1))
            frac = (x0 - x1) / max(x2 - x1, 1e-6)

        speed = rng.uniform(34.0, 56.0)  # px/s
        dur = (2.0 * (x2 - x1)) / speed

        heading_right = rng.choice([True, False])
        if heading_right:
            u = _inv_ease_in_out(frac)
            phase = 0.5 * dur * u
        else:
            u = _inv_ease_in_out(1.0 - frac)
            phase = 0.5 * dur * (1.0 + u)

        bob_amp = rng.uniform(4.5, 9.0)
        bob_dur = rng.uniform(2.6, 4.4)
        bob_delay = rng.uniform(0.0, bob_dur)

        species_name, species_children = species_pool[idx]
        fish_specs.append(
            {
                "id": idx,
                "login": login,
                "species": species_name,
                "children": species_children,
                "y": y_val,
                "scale": scale,
                "opacity": opacity,
                "x1": x1,
                "x2": x2,
                "dur": dur,
                "phase": phase,
                "bob_amp": bob_amp,
                "bob_dur": bob_dur,
                "bob_delay": bob_delay,
            }
        )

    # Depth sort: smaller (further) fish behind larger (closer) fish.
    fish_specs.sort(key=lambda item: item["scale"])

    style_lines: List[str] = []
    fish_layers: List[str] = []

    for spec in fish_specs:
        i = spec["id"]
        x1 = spec["x1"]
        x2 = spec["x2"]
        dur = spec["dur"]
        phase = spec["phase"]
        bob_amp = spec["bob_amp"]
        bob_dur = spec["bob_dur"]
        bob_delay = spec["bob_delay"]
        y = spec["y"]
        scale = spec["scale"]
        opacity = spec["opacity"]
        login = spec["login"]
        escaped_login = html.escape(login)

        # Label pill sized to username length; placed above the fish's dorsal fin.
        pill_w = max(54.0, len(login) * 6.5 + 18.0)
        pill_h = 19.0
        tall_bonus = 10.0 if spec["species"] == "angelfish" else 4.0
        label_y = -(28.0 * scale + tall_bonus + pill_h / 2.0)

        fish_inner = _clone_and_prepare_fish(spec["children"], rng)

        style_lines.append(
            f"""
    .fish-move-{i} {{
      animation: swim-x-{i} {dur:.2f}s ease-in-out -{phase:.2f}s infinite;
    }}
    @keyframes swim-x-{i} {{
      0% {{ transform: translateX({x1:.1f}px); }}
      50% {{ transform: translateX({x2:.1f}px); }}
      100% {{ transform: translateX({x1:.1f}px); }}
    }}
    .fish-flip-{i} {{
      transform-origin: 0px 0px;
      animation: flip-x-{i} {dur:.2f}s steps(1, end) -{phase:.2f}s infinite;
    }}
    @keyframes flip-x-{i} {{
      0% {{ transform: scaleX(1); }}
      50% {{ transform: scaleX(-1); }}
      100% {{ transform: scaleX(1); }}
    }}
    .fish-bob-{i} {{
      animation: bob-{i} {bob_dur:.2f}s ease-in-out -{bob_delay:.2f}s infinite;
    }}
    @keyframes bob-{i} {{
      0%, 100% {{ transform: translateY(-{bob_amp:.1f}px); }}
      50% {{ transform: translateY({bob_amp:.1f}px); }}
    }}""".rstrip()
        )

        fish_layers.append(
            f"""      <g transform="translate(0, {y:.1f})" opacity="{opacity:.2f}">
        <g class="fish-move-{i}">
          <g class="fish-bob-{i}">
            <g class="fish-label" transform="translate(0, {label_y:.1f})">
              <rect x="{-pill_w / 2.0:.1f}" y="{-pill_h / 2.0:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" rx="{pill_h / 2.0:.1f}" fill="#0B192C" fill-opacity="0.72" stroke="#E0F9FC" stroke-opacity="0.22" stroke-width="0.9"/>
              <text x="0" y="0.5">{escaped_login}</text>
            </g>
            <g class="fish-flip-{i}">
              <g transform="scale({scale:.3f})">
              {fish_inner}
              </g>
            </g>
          </g>
        </g>
      </g>"""
        )

    if not fish_layers:
        fish_layers.append(_build_empty_state())

    output_svg = bg_svg.replace("/* FISH_STYLES */", "\n".join(style_lines))
    output_svg = output_svg.replace(
        "<!-- FISH_LAYER -->", "\n".join(fish_layers)
    )

    badge_xml = (
        _build_badge(username, total_followers, count) if show_badge else ""
    )
    output_svg = output_svg.replace("<!-- BADGE_LAYER -->", badge_xml)

    # Validate assembled XML strictly before returning.
    ET.fromstring(output_svg)
    return output_svg


def parse_args(argv: List[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an animated SVG aquarium of your GitHub followers."
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("GITHUB_USERNAME", "iXenonN"),
        help="GitHub username (default: GITHUB_USERNAME env or iXenonN)",
    )
    parser.add_argument(
        "--output",
        default="followers_aquarium.svg",
        help="Output SVG file path (default: followers_aquarium.svg)",
    )
    parser.add_argument(
        "--bg",
        default="assets/aquarium_bg.svg",
        help="Aquarium background SVG template path",
    )
    parser.add_argument(
        "--fishes-dir",
        default="assets/fishes",
        help="Directory containing flat-vector fish SVGs",
    )
    parser.add_argument(
        "--max-fish",
        type=int,
        default=35,
        help="Maximum number of fish to render at once (default: 35)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional random seed for reproducible layouts",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use sample usernames instead of calling the GitHub API",
    )
    parser.add_argument(
        "--no-badge",
        action="store_true",
        help="Omit the corner follower count badge",
    )
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    args = parse_args(argv)
    if args.max_fish < 1:
        print("Error: --max-fish must be >= 1", file=sys.stderr)
        return 1

    rng = random.Random(args.seed)
    bg_path = Path(args.bg)
    fishes_dir = Path(args.fishes_dir)
    output_path = Path(args.output)

    bg_svg = bg_path.read_text(encoding="utf-8")
    fish_assets = load_fish_assets(fishes_dir)

    if args.demo:
        followers = DEMO_FOLLOWERS[: args.max_fish]
        total_followers = len(followers)
    else:
        try:
            followers, total_followers = fetch_followers(
                args.username, args.max_fish, rng
            )
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError) as exc:
            print(
                f"Error fetching followers for '{args.username}': {exc}",
                file=sys.stderr,
            )
            return 1

    final_svg = build_aquarium_svg(
        bg_svg=bg_svg,
        fish_assets=fish_assets,
        followers=followers,
        username=args.username,
        total_followers=total_followers,
        rng=rng,
        show_badge=not args.no_badge,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(final_svg, encoding="utf-8")
    print(
        f"Generated {output_path} for @{args.username}: "
        f"{len(followers)} fish swimming ({total_followers} total followers), "
        f"{len(final_svg):,} bytes."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
