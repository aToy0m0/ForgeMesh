#!/bin/sh
# Read the bundled skill or sample the original drawing. Run with any POSIX shell.
set -eu
usage() {
    printf '%s\n' 'Usage: sh .agents/skill.sh [en|ja|trace]' \
        'No argument prints the skill. en and ja show the illustrated guide as Markdown.' \
        'trace prints a brightness profile across the diagonal of the forearm plate.'
}
if [ "$#" -gt 1 ]; then usage >&2; exit 2; fi
cd "$(dirname "$0")/.."
skill=.agents/skills/forgemesh-mecha
case "${1-}" in
    '') cat "$skill/SKILL.md" ;;
    en) cat "$skill/references/white-armor.md" ;;
    ja) cat "$skill/references/white-armor.ja.md" ;;
    trace) exec "${PYTHON:-python}" line_profile.py "$skill/references/drawing.png" \
               711.75 260.35 721.1 277.38 --radius 4 ;;
    -h|--help) usage ;;
    *) usage >&2; exit 2 ;;
esac
