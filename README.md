# Yubi Challenge — Problem 1: High-Precision Bond Pricing Engine

Candidate: Mohd Bashar | VIT Bhopal | 23BCG10082

## Run (one command)
```
make run
```
or, with Docker:
```
docker run --rm $(docker build -q .)
```
Runs end-to-end on sample data (target: under 3 minutes).

## Tests
```
make test
```

## Layout
```
src/bondengine/   pricing engine (day-counts, schedules, pricing, risk, batch)
tests/            unit, edge-case, property-based and parity tests
docs/HANDOFF.md   project checklist + handoff notes
SUBMISSION.md     technical write-up (<= 800 words)
```

## Architecture
_To be filled as phases complete._
