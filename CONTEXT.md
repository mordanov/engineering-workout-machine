# Training Technology Demos

This project is a collection of small, independently deployable training applications that teach engineering concepts through guided interaction and observation.

## Language

**Lab**:
A self-contained application focused on one technology topic and deployed independently behind its own path prefix.
_Avoid_: module, demo service, page

**Scenario**:
A bounded experiment inside a lab with a stated learning objective, a prediction prompt, controls, observations, and an explanation.
_Avoid_: example, workflow, test

**Learner**:
A person using the labs to build engineering intuition through prediction and experimentation.
_Avoid_: user, student, operator

**Signal**:
An externally sourced, time-stamped item about AI engineering or software architecture, displayed with its origin and retrieval status.
_Avoid_: news item, post, trend

**Observation**:
Evidence produced by a scenario, such as latency, rows examined, cache hits, or deployment tradeoffs.
_Avoid_: result, log, metric
