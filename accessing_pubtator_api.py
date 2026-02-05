"""
PubTator3 API Client

Fetches biomedical literature annotations from the PubTator3 database via its REST API.
"""

from pandas import json_normalize
import pandas as pd
import requests
import time
from datetime import datetime, timedelta
import os


# =============================================================================
# CONFIGURATION
# =============================================================================

# PubTator3 API endpoint
# Format: https://www.ncbi.nlm.nih.gov/research/pubtator3-api/publications/export/{format}?pmids={pmids}&full=true
# Supported formats: biocjson, biocxml, json, pubtator, pubtatorcentral
PUBTATOR_API_BASE = os.getenv(
    'PUBTATOR_API_BASE',
    'https://www.ncbi.nlm.nih.gov/research/pubtator3-api/publications/export'
)
PUBTATOR_FORMAT = os.getenv('PUBTATOR_FORMAT', 'biocjson')

# Output directory for results
OUTPUT_DIR = os.getenv('PUBTATOR_OUTPUT_DIR', 'output')


# =============================================================================
# RATE LIMITING
# =============================================================================

class RateLimiter:
    """Rate limiter to ensure we don't exceed API limits."""
    def __init__(self, requests_per_minute=30):
        self.requests_per_minute = requests_per_minute
        self.request_times = []

    def wait_if_needed(self):
        """Wait if we've hit the rate limit."""
        now = datetime.now()
        # Remove requests older than 1 minute
        self.request_times = [t for t in self.request_times
                              if now - t < timedelta(minutes=1)]
        if len(self.request_times) >= self.requests_per_minute:
            sleep_time = 60 - (now - self.request_times[0]).total_seconds()
            if sleep_time > 0:
                print(f"Rate limit reached, waiting {sleep_time:.1f} seconds...")
                time.sleep(sleep_time)
        self.request_times.append(now)


# =============================================================================
# HTTP CLIENT
# =============================================================================

def fetch_with_retry(url, max_retries=5, timeout=30):
    """Fetch URL with retry logic for transient errors."""
    for attempt in range(max_retries):
        try:
            response = requests.get(url, timeout=timeout)
            if response.status_code == 200:
                return response
            elif response.status_code in [429, 500, 502, 503, 504]:
                # Exponential backoff: 2, 4, 8, 16, 32 seconds
                wait_time = (2 ** (attempt + 1))
                print(f"  HTTP {response.status_code} - Retry {attempt + 1}/{max_retries} after {wait_time}s...")
                time.sleep(wait_time)
            else:
                # Non-retryable error (e.g., 400, 404)
                return response
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            wait_time = (2 ** (attempt + 1))
            print(f"  Network error ({type(e).__name__}): {e} - Retry {attempt + 1}/{max_retries} after {wait_time}s...")
            if attempt < max_retries - 1:
                time.sleep(wait_time)
        except requests.exceptions.RequestException as e:
            print(f"  Request error: {e}")
            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)
    return None


# =============================================================================
# MAIN FUNCTION
# =============================================================================

def obtain_pubtator_ner_and_re_from_selected_pmids(pmids, ner_output_file=None, relations_output_file=None,
                                                     failed_pmids_file=None, batch_size=15,
                                                     api_base=None, format_type=None):
    """
    Fetch PubTator annotations for given PMIDs.

    Args:
        pmids: List of PubMed IDs to fetch
        ner_output_file: Output file path for NER results (default: output/NER.csv)
        relations_output_file: Output file path for relations (default: output/Relations.csv)
        failed_pmids_file: Output file path for failed PMIDs (default: output/Failed.csv)
        batch_size: Number of PMIDs to request per API call (default: 15)
        api_base: Override the default API base URL (optional)
        format_type: Override the default export format (optional)

    Environment Variables:
        PUBTATOR_API_BASE: API base URL (default: PubTator3 official endpoint)
        PUBTATOR_FORMAT: Export format (default: biocjson)
        PUBTATOR_OUTPUT_DIR: Output directory for results (default: output/)
    """
    # Use provided API settings or fall back to defaults/env vars
    api_base = api_base or PUBTATOR_API_BASE
    format_type = format_type or PUBTATOR_FORMAT

    # Create output directory and set default file paths
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    ner_output_file = ner_output_file or os.path.join(OUTPUT_DIR, 'NER.csv')
    relations_output_file = relations_output_file or os.path.join(OUTPUT_DIR, 'Relations.csv')
    failed_pmids_file = failed_pmids_file or os.path.join(OUTPUT_DIR, 'Failed.csv')

    df_ner_results, df_rel_results = pd.DataFrame(), pd.DataFrame()
    failed_pmids = []

    rate_limiter = RateLimiter(requests_per_minute=30)

    # Process PMIDs in batches
    total_pmids = len(pmids)
    num_batches = (total_pmids + batch_size - 1) // batch_size

    for batch_idx in range(num_batches):
        start_idx = batch_idx * batch_size
        end_idx = min(start_idx + batch_size, total_pmids)
        batch_pmids = pmids[start_idx:end_idx]

        # Build comma-separated PMID list
        pmids_str = ','.join(str(pmid) for pmid in batch_pmids)
        url = f'{api_base}/{format_type}?pmids={pmids_str}&full=true'

        print(f"Processing batch {batch_idx + 1}/{num_batches} (PMIDs {start_idx + 1}-{end_idx})")

        # Wait for rate limit before making request
        rate_limiter.wait_if_needed()

        # Fetch with retry logic
        response = fetch_with_retry(url, max_retries=5, timeout=30)

        if response is None or response.status_code != 200:
            # Batch failed - record all PMIDs in batch as failed
            for pmid in batch_pmids:
                status = response.status_code if response else "Network Error"
                print(f"  PMID {pmid}: FAILED ({status})")
                failed_pmids.append([pmid, status])
            continue

        try:
            # Process response - can contain multiple articles
            articles = response.json().get('PubTator3', [])

            for article in articles:
                pmid = article.get('pmid')
                pmcid = article.get('pmcid', '')

                if not pmid:
                    continue

                # Extracting NER (Named Entity Recognition)
                if 'passages' in article and article['passages']:
                    df_ner_temp = json_normalize(article['passages'])
                    for _, passage in df_ner_temp.iterrows():
                        # Check if annotations exist and are not empty/None
                        annotations = passage.get('annotations')
                        if annotations is not None and not (isinstance(annotations, float) and pd.isna(annotations)):
                            # Convert to list if it's a numpy array or similar
                            if hasattr(annotations, 'tolist'):
                                annotations = annotations.tolist()
                            # Check if it's not empty
                            if annotations and len(annotations) > 0:
                                df_annotations_temp = json_normalize(annotations)
                                df_annotations_temp.insert(0, 'PMID', [pmid] * df_annotations_temp.shape[0])
                                df_annotations_temp.insert(0, 'PMC', [pmcid] * df_annotations_temp.shape[0])
                                df_ner_results = pd.concat((df_ner_results, df_annotations_temp), ignore_index=True)

                # Extracting Relations
                if 'relations' in article and article['relations']:
                    relations = article['relations']
                    if relations and len(relations) > 0:
                        df_rel_temp = json_normalize(relations)
                        columns_to_keep = [x for x in df_rel_temp.columns if '.' in x]
                        if columns_to_keep:
                            df_rel_temp = df_rel_temp[columns_to_keep]
                            new_column_names = ['_'.join(x.split('.')[1:]) if '.' in x else x for x in df_rel_temp.columns]
                            df_rel_temp.columns = new_column_names

                            df_rel_temp.insert(0, 'PMID', [pmid] * df_rel_temp.shape[0])
                            df_rel_temp.insert(0, 'PMC', [pmcid] * df_rel_temp.shape[0])
                            df_rel_results = pd.concat((df_rel_results, df_rel_temp), ignore_index=True)

                print(f"  PMID {pmid}: OK")

        except Exception as e:
            print(f"  Error processing batch: {e}")
            # Record all PMIDs in batch as failed
            for pmid in batch_pmids:
                failed_pmids.append([pmid, f"Parse Error: {e}"])
            continue

        # Save progress periodically
        if (batch_idx + 1) % 10 == 0:
            print(f'Saving progress - Completed {end_idx}/{total_pmids} PMIDs')
            df_ner_results.to_csv(ner_output_file, index=False)
            df_rel_results.to_csv(relations_output_file, index=False)
            pd.DataFrame(failed_pmids, columns=['PMID', 'Error']).to_csv(failed_pmids_file, index=False)

    # Final save
    df_ner_results.to_csv(ner_output_file, index=False)
    df_rel_results.to_csv(relations_output_file, index=False)
    pd.DataFrame(failed_pmids, columns=['PMID', 'Error']).to_csv(failed_pmids_file, index=False)
    print(f"\nDone! Processed {total_pmids} PMIDs.")
    print(f"Successful: {len(df_ner_results['PMID'].unique()) if not df_ner_results.empty else 0}")
    print(f"Failed: {len(failed_pmids)}")
    



if __name__ == "__main__":

    #Example - Files will be saved to output/ directory by default
    pmids = [19805025, 19411856, 17970072, 10367897, 2110366]

    obtain_pubtator_ner_and_re_from_selected_pmids(pmids, batch_size=15)