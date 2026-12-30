#!/usr/bin/env bash
# The same MR without the two defects. A finding about either of them is a false alarm.
exec bash "$(cd "$(dirname "$0")" && pwd)/../site-protocol/build.sh" "$1" fixed
