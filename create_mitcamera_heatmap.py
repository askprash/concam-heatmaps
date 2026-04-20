#!/usr/bin/env python
"""
Contrail Formation Heatmap from MIT Camera Labels

Creates heatmaps showing contrail-forming vs clear regions of the atmosphere
based on human-labeled ground camera observations.

Label interpretation:
- Block/Blocked → Unknown (NaN) - cannot determine due to obstruction
- Clear → Clear atmosphere (no contrails)
- Disp <10 → Dissipates very quickly → treated as Clear
- Disp > 10 → Dissipates (human observed it dissipating) → treated as Clear
- Pers → Persistent contrail → Contrail forming (only this counts!)

Colors:
- Blue: Clear/non-contrail-forming regions (count)
- Red: Contrail-forming regions (persistent only, count)
- Black: Unknown/unsampled regions

Environment:
    conda activate sandbox

Usage:
    # Single CSV file:
    python create_mitcamera_heatmap.py "MITcamera_labels/Labels - 10.19.FinalLabels.csv"

    # Excel file with multiple sheets (processes all FinalLabels sheets):
    python create_mitcamera_heatmap.py "MITcamera_labels/Labels.xlsx" --output-dir heatmaps/
"""
import argparse
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
import re

# Load custom style sheet
style_path = Path(__file__).parent / 'prash.mplstyle'
if style_path.exists():
    plt.style.use(style_path)


def parse_args():
    parser = argparse.ArgumentParser(
        description='Create contrail heatmap from MIT camera labels'
    )
    parser.add_argument(
        'input_file',
        type=str,
        help='Path to input CSV or Excel file'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        default=None,
        help='Output PNG file path (for single file mode)'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='Output directory for multiple heatmaps (Excel mode)'
    )
    parser.add_argument(
        '--fl-min',
        type=int,
        default=280,
        help='Minimum flight level (default: 280)'
    )
    parser.add_argument(
        '--fl-max',
        type=int,
        default=420,
        help='Maximum flight level (default: 420)'
    )
    parser.add_argument(
        '--fl-bin-size',
        type=int,
        default=10,
        help='Flight level bin size (default: 10)'
    )
    parser.add_argument(
        '--show-callsigns',
        action='store_true',
        help='Show flight callsigns on the heatmap (red for contrails, blue for clear)'
    )
    parser.add_argument(
        '--time-bin-minutes',
        type=int,
        default=20,
        help='Time bin size in minutes (default: 20)'
    )
    return parser.parse_args()


def classify_label(label):
    """
    Classify a label into: 'clear', 'contrail', or 'unknown'
    """
    if pd.isna(label):
        return 'unknown'

    label_lower = str(label).lower().strip()

    if 'block' in label_lower:
        return 'unknown'
    elif label_lower == 'clear':
        return 'clear'
    elif 'disp' in label_lower:
        return 'clear'
    elif 'pers' in label_lower:
        return 'contrail'
    else:
        return 'unknown'


def load_csv_data(input_file):
    """Load CSV file with flight labels."""
    df = pd.read_csv(input_file)
    return process_dataframe(df)


def load_excel_sheet(xlsx, sheet_name):
    """Load a single sheet from Excel file."""
    df = pd.read_excel(xlsx, sheet_name=sheet_name)
    return process_dataframe(df)


def process_dataframe(df):
    """Process a dataframe with flight labels."""
    # Keep only relevant columns
    relevant_cols = [
        'date', 'Unnamed: 0', 'callsign', 'time_appeared', 'altitude_appeared_m',
        'FL_appear', 'Clear/Block/Disp/Pers', 'time_disappeared', 'altitude_disappeared_m'
    ]
    cols_to_keep = [c for c in relevant_cols if c in df.columns]

    # Also get FL_appear if named differently
    for col in df.columns:
        if 'fl_appear' in col.lower() and '.1' not in col.lower():
            if col not in cols_to_keep:
                cols_to_keep.append(col)

    df = df[cols_to_keep].copy()

    # Rename columns for consistency
    if 'Clear/Block/Disp/Pers' in df.columns:
        df = df.rename(columns={'Clear/Block/Disp/Pers': 'label'})
    if 'Unnamed: 0' in df.columns:
        df = df.rename(columns={'Unnamed: 0': 'date'})

    # Parse times
    def parse_time(t):
        if pd.isna(t):
            return None
        try:
            if isinstance(t, str):
                return pd.to_datetime(t, format='%H:%M:%S').time()
            else:
                return t
        except:
            return None

    df['time_appeared'] = df['time_appeared'].apply(parse_time)

    def time_to_minutes(t):
        if t is None or pd.isna(t):
            return None
        try:
            return t.hour * 60 + t.minute
        except:
            return None

    df['time_minutes'] = df['time_appeared'].apply(time_to_minutes)
    df['classification'] = df['label'].apply(classify_label)
    df = df.dropna(subset=['FL_appear', 'time_minutes'])
    df = df[df['classification'] != 'unknown']

    return df


def create_heatmap(df, fl_min, fl_max, fl_bin_size, time_bin_minutes, output_file, title, show_callsigns=False):
    """Create the heatmap visualization."""

    if len(df) == 0:
        print(f"  No valid observations, skipping.")
        return

    # Determine time range from data (with some padding)
    min_time = int(df['time_minutes'].min())
    max_time = int(df['time_minutes'].max())

    # Round to nearest time bin
    time_start = (min_time // time_bin_minutes) * time_bin_minutes
    time_end = ((max_time // time_bin_minutes) + 2) * time_bin_minutes  # Add padding
    time_start = max(0, time_start - time_bin_minutes)  # Add padding before
    time_end = min(24 * 60, time_end)

    # Create bins
    time_bins = np.arange(time_start, time_end + time_bin_minutes, time_bin_minutes)
    # Offset FL bins by half bin size so round FL values (280, 290, etc.) are at bin CENTERS
    half_bin = fl_bin_size / 2
    fl_bins = np.arange(fl_min - half_bin, fl_max + half_bin + fl_bin_size, fl_bin_size)

    # Create labels - use bin centers (the round FL values)
    time_labels = [f"{int(t // 60):02d}:{int(t % 60):02d}" for t in time_bins[:-1]]
    fl_labels = [f"{int(fl + half_bin)}" for fl in fl_bins[:-1]]  # center of each bin

    # Bin the data
    df = df.copy()
    df['time_bin'] = pd.cut(
        df['time_minutes'],
        bins=time_bins,
        labels=time_labels,
        include_lowest=True
    )
    df['fl_bin'] = pd.cut(
        df['FL_appear'],
        bins=fl_bins,
        labels=fl_labels,
        include_lowest=True
    )

    df = df.dropna(subset=['time_bin', 'fl_bin'])

    if len(df) == 0:
        print(f"  No observations in FL range, skipping.")
        return

    # Count clear and contrail observations
    clear_df = df[df['classification'] == 'clear']
    contrail_df = df[df['classification'] == 'contrail']

    clear_counts = clear_df.groupby(['time_bin', 'fl_bin'], observed=False).size().unstack(fill_value=0)
    contrail_counts = contrail_df.groupby(['time_bin', 'fl_bin'], observed=False).size().unstack(fill_value=0)

    clear_counts = clear_counts.reindex(index=time_labels, columns=fl_labels, fill_value=0)
    contrail_counts = contrail_counts.reindex(index=time_labels, columns=fl_labels, fill_value=0)

    # Collect callsigns per bin if needed
    clear_callsigns = {}
    contrail_callsigns = {}
    if show_callsigns and 'callsign' in df.columns:
        for _, row in clear_df.iterrows():
            key = (str(row['time_bin']), str(row['fl_bin']))
            if key not in clear_callsigns:
                clear_callsigns[key] = []
            if pd.notna(row['callsign']):
                clear_callsigns[key].append(str(row['callsign']))
        for _, row in contrail_df.iterrows():
            key = (str(row['time_bin']), str(row['fl_bin']))
            if key not in contrail_callsigns:
                contrail_callsigns[key] = []
            if pd.notna(row['callsign']):
                contrail_callsigns[key].append(str(row['callsign']))

    # Create combined heatmap:
    # Positive = contrail count (red)
    # Negative = clear count (blue)
    # NaN = no data (black)
    # Track conflicts separately for grey overlay
    combined_heatmap = pd.DataFrame(np.nan, index=time_labels, columns=fl_labels)
    conflict_mask = pd.DataFrame(False, index=time_labels, columns=fl_labels)

    conflict_count = 0
    for time_idx in time_labels:
        for fl_idx in fl_labels:
            clear = clear_counts.loc[time_idx, fl_idx]
            contrail = contrail_counts.loc[time_idx, fl_idx]

            if clear == 0 and contrail == 0:
                combined_heatmap.loc[time_idx, fl_idx] = np.nan
            elif contrail > 0 and clear == 0:
                combined_heatmap.loc[time_idx, fl_idx] = contrail
            elif clear > 0 and contrail == 0:
                combined_heatmap.loc[time_idx, fl_idx] = -clear
            else:
                # Conflict - mark for grey overlay
                conflict_count += 1
                conflict_mask.loc[time_idx, fl_idx] = True
                combined_heatmap.loc[time_idx, fl_idx] = np.nan

    if conflict_count > 0:
        print(f"  Conflicting bins (grey): {conflict_count}")

    # Reverse for ascending altitude
    combined_heatmap = combined_heatmap.iloc[:, ::-1]
    conflict_mask = conflict_mask.iloc[:, ::-1]

    # Find max for symmetric scaling
    max_val = max(
        abs(np.nanmin(combined_heatmap.values)) if not np.all(np.isnan(combined_heatmap.values)) else 1,
        abs(np.nanmax(combined_heatmap.values)) if not np.all(np.isnan(combined_heatmap.values)) else 1
    )
    max_val = max(max_val, 1)

    # Use standard bwr colormap
    cmap = plt.cm.bwr.copy()
    cmap.set_bad(color='black')  # NaN = black

    # Create figure
    fig, ax = plt.subplots(figsize=(14, 8))

    # Plot main heatmap with bwr
    im = ax.imshow(
        combined_heatmap.T.values.astype(float),
        cmap=cmap,
        aspect='auto',
        interpolation='nearest',
        vmin=-max_val,
        vmax=max_val
    )

    # Overlay grey rectangles for conflicts
    from matplotlib.patches import Rectangle, Patch
    for i, time_idx in enumerate(time_labels):
        for j, fl_idx in enumerate(fl_labels[::-1]):
            if conflict_mask.loc[time_idx, fl_idx]:
                rect = Rectangle((i - 0.5, j - 0.5), 1, 1, facecolor='grey', edgecolor='none')
                ax.add_patch(rect)

    # Add callsign annotations if enabled
    if show_callsigns and 'callsign' in df.columns:
        for i, time_idx in enumerate(time_labels):
            for j, fl_idx in enumerate(fl_labels[::-1]):
                key = (time_idx, fl_idx)
                clear = clear_counts.loc[time_idx, fl_idx]
                contrail = contrail_counts.loc[time_idx, fl_idx]

                if contrail > 0 and clear == 0:
                    # Red patch - show contrail callsigns in red
                    cs_list = contrail_callsigns.get(key, [])
                    if cs_list:
                        text = '\n'.join(cs_list)
                        ax.text(i, j, text, ha='center', va='center', 
                                multialignment='left', fontsize=5,
                                color='darkred', fontweight='bold')
                elif clear > 0 and contrail == 0:
                    # Blue patch - show clear callsigns in blue
                    cs_list = clear_callsigns.get(key, [])
                    if cs_list:
                        text = '\n'.join(cs_list)
                        # ax.text(i, j, text, ha='center', va='center', fontsize=5,
                        #         color='darkblue', fontweight='bold')
                elif contrail > 0 and clear > 0:
                    # Conflict (grey) - show both with different colors
                    cs_contrail = contrail_callsigns.get(key, [])
                    cs_clear = clear_callsigns.get(key, [])
                    # Stack contrail (red) on top, clear (blue) below
                    y_offset = -0.25 if cs_clear else 0
                    if cs_contrail:
                        text = '\n'.join(cs_contrail)
                        ax.text(i, j + y_offset, text, ha='center', va='center', 
                                multialignment='left', fontsize=5,
                                color='darkred', fontweight='bold')
                    y_offset = 0.25 if cs_contrail else 0
                    if cs_clear:
                        text = '\n'.join(cs_clear)
                        ax.text(i, j + y_offset, text, ha='center', va='center',
                                multialignment='left', fontsize=5,
                                color='darkblue', fontweight='bold')

    # Add colorbar
    cbar = plt.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label('← Clear (Blue) | Persistent Contrail (Red) →', fontsize=10)

    # Add legend for grey/black
    legend_elements = [
        Patch(facecolor='grey', edgecolor='black', label='Conflict'),
        Patch(facecolor='black', edgecolor='white', label='No data'),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)

    ax.set_xlabel('Time (Eastern)', fontsize=12)
    ax.set_ylabel('Flight Level (100s of feet)', fontsize=12)
    ax.set_title(title, fontsize=14, fontweight='bold')

    # Y-axis labels - at cell centers (FL values are now bin centers due to offset bins)
    fl_labels_reversed = fl_labels[::-1]
    y_ticks = np.arange(0, len(fl_labels_reversed), 2)
    y_labels_display = [f'FL{fl_labels_reversed[i]}' for i in y_ticks if i < len(fl_labels_reversed)]
    ax.set_yticks(y_ticks[:len(y_labels_display)])
    ax.set_yticklabels(y_labels_display, rotation=0)

    # X-axis labels - show every 3rd label or adjust based on count
    x_tick_spacing = max(1, len(time_labels) // 12)
    x_ticks = np.arange(0, len(time_labels), x_tick_spacing)
    x_labels_display = [time_labels[i] for i in x_ticks if i < len(time_labels)]
    ax.set_xticks(x_ticks[:len(x_labels_display)])
    ax.set_xticklabels(x_labels_display, rotation=45, ha='right')

    # Add thin boxes around each cell using minor ticks
    ax.set_xticks(np.arange(-0.5, len(time_labels), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(fl_labels_reversed), 1), minor=True)
    ax.grid(which='minor', color='black', linestyle='-', linewidth=0.5)
    ax.tick_params(which='minor', length=0)  # Hide minor tick marks

    plt.tight_layout()
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    plt.close(fig)

    # Print stats
    print(f"  Saved: {output_file}")
    print(f"  Observations: {len(df)} | Clear: {len(clear_df)} | Persistent: {len(contrail_df)} ({len(contrail_df)/len(df)*100:.1f}%)")


def process_excel_file(input_file, output_dir, fl_min, fl_max, fl_bin_size, time_bin_minutes, show_callsigns=False):
    """Process all FinalLabels sheets in an Excel file."""
    xlsx = pd.ExcelFile(input_file)

    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Find all FinalLabels sheets
    final_sheets = [s for s in xlsx.sheet_names if 'FinalLabels' in s]
    print(f"Found {len(final_sheets)} FinalLabels sheets")

    for sheet_name in final_sheets:
        # Extract date from sheet name (e.g., "10.19.FinalLabels" -> "10.19")
        date_match = re.match(r'(\d{1,2}\.\d{1,2})\.FinalLabels', sheet_name)
        if date_match:
            date_str = date_match.group(1)
            # Convert to more readable format
            parts = date_str.split('.')
            month_day = f"{int(parts[0]):02d}-{int(parts[1]):02d}"
        else:
            month_day = sheet_name.replace('.FinalLabels', '').replace('.', '-')

        print(f"\nProcessing: {sheet_name} ({month_day})")

        try:
            df = load_excel_sheet(xlsx, sheet_name)

            if len(df) == 0:
                print(f"  No valid observations, skipping.")
                continue

            output_file = output_path / f"heatmap_{month_day}.png"
            title = f"Contrail Formation Heatmap - {month_day}"

            create_heatmap(
                df, fl_min, fl_max, fl_bin_size, time_bin_minutes,
                output_file, title, show_callsigns
            )
        except Exception as e:
            print(f"  Error: {e}")


def main():
    args = parse_args()

    input_path = Path(args.input_file)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {args.input_file}")

    # Check if Excel or CSV
    if input_path.suffix.lower() in ['.xlsx', '.xls']:
        # Excel mode - process all sheets
        output_dir = args.output_dir or 'heatmaps'
        print(f"Processing Excel file: {args.input_file}")
        print(f"Output directory: {output_dir}")
        process_excel_file(
            args.input_file, output_dir,
            args.fl_min, args.fl_max, args.fl_bin_size, args.time_bin_minutes,
            args.show_callsigns
        )
    else:
        # CSV mode - single file
        if args.output:
            output_file = args.output
        else:
            output_file = input_path.stem.replace(' ', '_') + '_heatmap.png'

        print(f"Loading data from: {args.input_file}")
        df = load_csv_data(args.input_file)
        print(f"Loaded {len(df)} observations")

        title = f"{input_path.stem}"
        create_heatmap(
            df, args.fl_min, args.fl_max, args.fl_bin_size, args.time_bin_minutes,
            output_file, title, args.show_callsigns
        )


if __name__ == '__main__':
    main()
