import stim
import pymatching
import sinter
import numpy as np


def main():
    print("Stim:", stim.__version__)
    print("PyMatching:", pymatching.__version__)
    print("sinter:", sinter.__version__)

    # Generate a small rotated surface-code memory experiment.
    circuit = stim.Circuit.generated(
        "surface_code:rotated_memory_x",
        distance=3,
        rounds=3,
        after_clifford_depolarization=0.001,
        before_round_data_depolarization=0.001,
        before_measure_flip_probability=0.001,
        after_reset_flip_probability=0.001,
    )

    print("Circuit generated.")
    print("Qubits:", circuit.num_qubits)
    print("Detectors:", circuit.num_detectors)
    print("Observables:", circuit.num_observables)

    # Build detector error model.
    dem = circuit.detector_error_model(decompose_errors=True)

    # Build MWPM decoder.
    matching = pymatching.Matching.from_detector_error_model(dem)

    # Sample detector events and observables.
    sampler = circuit.compile_detector_sampler()
    shots = 1000
    dets, obs = sampler.sample(shots, separate_observables=True)

    predictions = matching.decode_batch(dets)
    logical_errors = np.any(predictions != obs, axis=1)

    print("Shots:", shots)
    print("Logical errors:", np.sum(logical_errors))
    print("Logical error rate:", np.mean(logical_errors))

    # Basic sinter test.
    tasks = [
        sinter.Task(
            circuit=circuit,
            json_metadata={
                "code": "surface_code",
                "distance": 3,
                "rounds": 3,
                "p": 0.001,
            },
        )
    ]

    stats = sinter.collect(
        num_workers=2,
        tasks=tasks,
        decoders=["pymatching"],
        max_shots=1000,
        max_errors=100,
    )

    print("sinter results:")
    for stat in stats:
        print(stat)

    print("\n All good Boss")
    print(r"""
MMMMMMMMMMMMMMMMMMMMMMMMWxc,`,;xNMMMMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMMMO.       .xMMMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMMN.          XMMMMMMMO,,NMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMMN           KMMMMMMK  `WMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMMMx.        dMMMMMMM:  :odKMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMMWWXo:`'`:oXMMMMMMMk.     'MMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMWx`   .,;;:`.';x0Oxl`       `MMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMX,                      .:,,cXMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMO.                  .`:oOWMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMk    .             xWMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMO    ;d             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMX.   ,Wx             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMW`   'NMx             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMM;    0MMx             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMx    oMMMd             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMM'   ,WMMMd             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMKl;oNMMMMd             xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     ;W`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     cM`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     ;M`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMd     ;M`     xMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMO     oM:     OMMMMMMMMMMMMMMMMMMMMMMMM
MMMMMMMMMMMMMMMMMMMMMM0c:ckMMWkc:cOMMMMMMMMMMMMMMMMMMMMMMMMM
""")

if __name__ == "__main__":
    main()