#!/bin/bash
# Step A of lever D on .124 (the ICD candidate 0.1.108-defer: rounds A0, A2-A8) - what the queue starts once
# a/READY exists (README.md, "Arming it"). Everything is in run_step.sh; this only names the step.
exec bash "$(dirname "$0")/run_step.sh" A
