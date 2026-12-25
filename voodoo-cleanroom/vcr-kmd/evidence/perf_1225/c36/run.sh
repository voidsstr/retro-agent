#!/bin/bash
# The ICD 0.1.110-c36 step on .124 (RETROGL_C36 0 against 1, clean-room lane) - what the queue starts once
# run/READY exists (README.md, "Arming it"). Everything is in run_step.sh; this only names it.
exec bash "$(dirname "$0")/run_step.sh"
