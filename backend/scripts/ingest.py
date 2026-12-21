# Parse simple command-line arguments for document ingestion.
import argparse
# Print the summary as readable JSON.
import json
# Convert user-supplied folder names into paths.
from pathlib import Path
# Import the integrated ingestion service.
from knowledge_hub.ingest.index_documents import ingest_folder

# Create the command-line parser for the ingest operation.
parser = argparse.ArgumentParser(description="Load, chunk, embed, and persist local documents.")
# Require an input folder that contains PDFs, TXT, or Markdown files.
parser.add_argument("--path", type=Path, required=True, help="Folder containing source documents")
# Let a learner choose the simple recursive or embedding-based semantic experiment.
parser.add_argument("--chunking", choices=["recursive", "semantic"], default="recursive")
# Read the command-line options supplied by the user.
arguments = parser.parse_args()
# Ingest the folder using the selected chunking approach.
report = ingest_folder(arguments.path, strategy=arguments.chunking)
# Print the report so the learner can save reproducible evidence.
print(json.dumps(report, indent=2))

