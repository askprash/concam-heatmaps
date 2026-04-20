# MIT Camera Contrail Heatmaps

Small workflow for turning MIT ground-camera flight labels into heatmaps.

## Files
- `create_mitcamera_heatmap.py`: heatmap generation script.
- `Labels_20260420.xlsx`: latest label workbook used for batch runs.
- `README.md`: this short workflow note.

## Environment
Use the existing Python/conda environment with pandas and matplotlib:
```bash
conda activate sandbox
```
Needed packages: `numpy`, `pandas`, `matplotlib`, and Excel support.

## Label Meaning
- `Pers` means persistent contrail and is plotted as red.
- `Clear`, `Disp <10`, and `Disp > 10` are plotted as clear/blue.
- `Block` or blank/unknown labels are dropped from the plotted counts.
- Grey cells mean clear and persistent observations landed in the same bin.
- Black cells mean no plotted observation for that time/flight-level bin.

## Run All Workbook Sheets
The workbook mode scans sheets whose names contain `FinalLabels`.
```bash
python create_mitcamera_heatmap.py Labels_20260420.xlsx \
  --output-dir heatmaps_callsigns \
  --fl-min 260 \
  --fl-max 470 \
  --show-callsigns
```
This creates one PNG per valid day, named like `heatmap_10-19.png`.

## Run One CSV
If a single sheet is exported as CSV, run it directly:
```bash
python create_mitcamera_heatmap.py "Labels - 10.19.FinalLabels.csv" \
  --output heatmap_10-19.png \
  --fl-min 260 \
  --fl-max 450 \
  --show-callsigns
```
Use `--time-bin-minutes` for the default 20-minute time bins.
Use `--fl-bin-size` for the default 10-flight-level altitude bins.
Generated heatmaps are outputs; keep source labels and script under version control.
