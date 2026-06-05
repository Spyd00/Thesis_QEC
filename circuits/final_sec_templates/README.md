# Final SEC templates

This folder contains paper-transcribed `.stim` circuits for final thesis benchmarks.

Each template must:

1. Be a valid Stim circuit.
2. Include `DETECTOR` annotations.
3. Include `OBSERVABLE_INCLUDE`.
4. Be noiseless by default.
5. Use `# QEC_ROLE ...` comments to tag locations where systematic faults may be inserted.

Example role tags:

```stim
# QEC_ROLE ancilla_reset:z0
R 9

# QEC_ROLE data_ancilla_coupling:z0:cnot0
CX 0 9

# QEC_ROLE ancilla_measurement:z0
M 9