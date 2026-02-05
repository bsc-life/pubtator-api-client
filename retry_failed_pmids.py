
import pandas as pd
import os
from accessing_pubtator_api import obtain_pubtator_ner_and_re_from_selected_pmids

def retry_failed(failed_file='output/Failed.csv', output_dir='output_retry'):
    if not os.path.exists(failed_file):
        # Fallback to current directory if output/Failed.csv isn't found
        if os.path.exists('PMIDs_failed.csv'):
            failed_file = 'PMIDs_failed.csv'
        else:
            print(f"Error: {failed_file} not found.")
            return

    print(f"Reading failed PMIDs from {failed_file}...")

    # Read failed PMIDs
    try:
        df_failed = pd.read_csv(failed_file)
        # Handle both cases: with header 'PMID' or default '0'
        if 'PMID' in df_failed.columns:
            pmids = df_failed['PMID'].tolist()
        elif '0' in df_failed.columns:
            pmids = df_failed['0'].tolist()
        else:
            # Maybe no header at all?
            df_failed = pd.read_csv(failed_file, header=None)
            pmids = df_failed[0].tolist()
    except Exception as e:
        print(f"Error reading {failed_file}: {e}")
        return

    print(f"Found {len(pmids)} failed PMIDs. Retrying...")

    # Set output files for retry
    os.makedirs(output_dir, exist_ok=True)
    ner_out = os.path.join(output_dir, 'NER_retry.csv')
    rel_out = os.path.join(output_dir, 'Relations_retry.csv')
    failed_out = os.path.join(output_dir, 'Failed_retry.csv')

    # Run the retrieval
    obtain_pubtator_ner_and_re_from_selected_pmids(
        pmids, 
        ner_output_file=ner_out, 
        relations_output_file=rel_out, 
        failed_pmids_file=failed_out,
        batch_size=10 # Slightly smaller batch size might help with stability
    )

if __name__ == "__main__":
    retry_failed()
