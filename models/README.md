# TrafficCam plate detector

The application expects `license_plate_detector.pt` in this directory by
default. The local checkpoint was sourced from:

`minhhieu-2003/AI-Traffic-Analysis/weights/plate/license_plate_detector.pt`

SHA-256:
`2251E650D2AFFC300D538B8DCAE24D90B52C3DBC7FA3FF674390941A8188A19E`

The `.pt` file is intentionally ignored by Git because it is a generated/binary
model artifact. To use a different detector, select it in the application or
set the `TRACKING_CAR_MODEL` environment variable.
