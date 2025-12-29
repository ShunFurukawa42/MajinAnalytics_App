
import os
import glob

script_dir = os.path.dirname(os.path.abspath(__file__))
csv_files = glob.glob(os.path.join(script_dir, "order_analysis*.csv"))

# latest_file = max(csv_files, key=os.path.getmtime)
latest_file = os.path.join(script_dir, "order_analysis_20251219_115317.csv")

print(f"Reading: {latest_file}")
with open(latest_file, 'rb') as f:
    # Read finding the header line roughly
    content = f.read(1000)
    print(content)
    print("--- HEX ---")
    print(content.hex())
