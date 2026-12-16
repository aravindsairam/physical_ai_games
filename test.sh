#!/usr/bin/env bash
# Run all unit tests. They need no simulator and cost nothing.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
source env.sh
failed=0
for tests in ros2_ws/src/arm_games_{common,skills,agent}/test sim/tests; do
  echo "== $tests"
  python3 -m pytest "$tests" -q || failed=1
done
exit $failed
