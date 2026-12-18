# 🐠 GitHub Profile Aquarium

Turn your GitHub followers into a lively, pure-vector animated coral-reef aquarium right inside your profile `README.md`!

![Followers Aquarium](./followers_aquarium.svg)

## ✨ Features

- **7 cohesive flat-vector fish species** (`assets/fishes/`): Clownfish, Blue Tang, Yellow Tang, Angelfish, Coral Betta, Pufferfish, and Butterflyfish — all animated with gently wagging tails around exact body joints.
- **Pure-vector animated coral reef** (`assets/aquarium_bg.svg`): Suspended LED light bar, volumetric shimmering rays, drifting water surface ripples, swaying kelp & coral fronds, rising bubbles, sandy dunes, and warm terracotta tank rim.
- **True random spawning & natural swimming**:
  - Stratified random Y distribution across the entire water column so fish never clump together.
  - Synchronized negative CSS animation delays on horizontal patrol (`swim-x`) and horizontal mirror flip (`scaleX`), so every fish spawns at a genuinely random X position and direction.
  - Smooth turnarounds at the patrol edges — **zero backward swimming**.
  - Depth sorting (smaller distant fish behind larger foreground fish) and gentle vertical bobbing.
  - Upright, readable username pills placed outside the mirror flip transform.
- **Zero external dependencies**: Uses only Python 3.10+ standard library.
- **No hardcoded secrets**: Optionally reads `GITHUB_TOKEN` from the environment; works unauthenticated for public profiles.

## 🚀 Quick Start

```bash
# Generate with your real GitHub followers
python githubAquarium.py --username iXenonN

# Optional: use a token via environment variable for higher rate limits
GITHUB_TOKEN=your_token python githubAquarium.py --username iXenonN

# Preview offline with sample usernames
python githubAquarium.py --demo --seed 42
```

### CLI Options

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--username` | `$GITHUB_USERNAME` or `iXenonN` | GitHub username to fetch followers for |
| `--output` | `followers_aquarium.svg` | Output SVG file path |
| `--bg` | `assets/aquarium_bg.svg` | Aquarium background SVG template |
| `--fishes-dir` | `assets/fishes` | Directory containing fish SVG assets |
| `--max-fish` | `35` | Maximum number of fish rendered at once |
| `--seed` | `None` | Optional integer seed for reproducible layouts |
| `--demo` | `False` | Use sample usernames without calling the GitHub API |
| `--no-badge` | `False` | Hide the top-right follower count pill |

## 🤖 Automatic Daily Updates

The included workflow at `.github/workflows/update-aquarium.yml` runs automatically every day at `00:00 UTC` (and manually via `workflow_dispatch`), regenerates `followers_aquarium.svg` using `secrets.GITHUB_TOKEN`, and commits it if changed.

### Embed in Your GitHub Profile README

```markdown
![My Followers Aquarium](https://raw.githubusercontent.com/<YOUR_USERNAME>/<REPO_NAME>/main/followers_aquarium.svg)
```
