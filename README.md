# PubTator3 API Client

Fetch biomedical literature annotations from the [PubTator3](https://www.ncbi.nlm.nih.gov/research/pubtator3/) database via its REST API.

## Quick Start

### 0. Install uv (Recommended)

```bash
# On Linux/macOS
curl -LsSf https://astral.sh/uv/install.sh | sh

# On Windows (PowerShell)
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# Or via pip
pip install uv
```

**Documentation**: https://docs.astral.sh/uv/getting-started/installation/

### 1. Install Dependencies

```bash
# Using uv (recommended) - single command setup
uv sync

# Or using pip
pip install pandas requests
```

### 2. Run the Script

Edit the `pmids` list in [`accessing_pubtator_api.py`](accessing_pubtator_api.py), then run:

```bash
uv run python accessing_pubtator_api.py
```

Output files are saved to the `output/` directory:
- `NER.csv` - Named Entity Recognition annotations (genes, diseases, chemicals, etc.)
- `Relations.csv` - Extracted relations between entities
- `Failed.csv` - List of PMIDs that failed to fetch

## Usage

### Basic Example

```python
from accessing_pubtator_api import obtain_pubtator_ner_and_re_from_selected_pmids

pmids = [19805025, 19411856, 17970072, 10367897, 2110366]

# Uses default output files: output/NER.csv, output/Relations.csv, output/Failed.csv
obtain_pubtator_ner_and_re_from_selected_pmids(pmids, batch_size=15)
```

### Custom Output Files

```python
obtain_pubtator_ner_and_re_from_selected_pmids(
    pmids,
    ner_output_file='my_ner_results.csv',
    relations_output_file='my_relations.csv',
    failed_pmids_file='my_failed_pmids.csv',
    batch_size=10
)
```

### Environment Variables

```bash
# Custom API endpoint
export PUBTATOR_API_BASE="https://mirror.com/api/export"

# Export format (biocjson, biocxml, json, pubtator, pubtatorcentral)
export PUBTATOR_FORMAT="json"

# Custom output directory
export PUBTATOR_OUTPUT_DIR="results"

uv run python accessing_pubtator_api.py
```

## Output Files

| File | Description |
|------|-------------|
| `output/NER.csv` | Entity annotations (genes, diseases, chemicals, variants, species). Columns include: PMC, PMID, entity text, locations, type, name, identifier |
| `output/Relations.csv` | Relations between entities (treat, cause, interact, etc.). Includes relation type, source, and target entities |
| `output/Failed.csv` | PMIDs that failed to fetch with error codes |

## Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `batch_size` | `15` | PMIDs per API request (10-20 recommended) |
| `api_base` | PubTator3 official | Override API endpoint |
| `format` | `biocjson` | Export format |

## Troubleshooting

| Error | Solution |
|-------|----------|
| **502 Bad Gateway** | Reduce `batch_size` to 10, check connection |
| **429 Rate Limit** | Built-in rate limiter prevents this; check for other scripts |
| **Timeout** | Reduce `batch_size`, check internet connection |

## API Details

- **Rate Limit**: ~30 requests/minute
- **Retry Logic**: Automatic retries for 502/503/504 errors with exponential backoff
- [PubTator3 API Documentation](https://www.ncbi.nlm.nih.gov/research/pubtator3/api) | [Tutorial](https://www.ncbi.nlm.nih.gov/research/pubtator3/tutorial)
