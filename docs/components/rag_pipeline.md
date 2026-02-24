# RAG Pipeline

## General

The RAG (Retrieval-Augmented Generation) pipeline ingests clinical documents into AWS Bedrock Knowledge Base, making them searchable for the LLM. This is primarily AWS-managed infrastructure with custom scripts for document management.

**Key responsibilities:**
- Upload documents to S3
- Trigger ingestion into Bedrock Knowledge Base
- Monitor ingestion status
- Test retrieval quality
- Tune chunking and embedding parameters

**Tech stack:** AWS S3, AWS Bedrock Knowledge Base, Titan Embeddings, Lambda (optional), Python scripts

**Status:** 🚧 Not yet implemented - coming in Phase 1

**Architecture:**
```
Documents → S3 → Bedrock KB → Chunking → Titan Embeddings → Vector Store
```

## Knowledge Base (Current Setup)

- Knowledge Base Name: capstone-dev-knowledge-base
- Embedding Model: Titan Text Embeddings v2
- Vector Store: Amazon OpenSearch Serverless
- Vector Dimensions: 1024
- S3 Data Source: capstone-dev-kb-docs-387197481800

## Creation Steps

- Navigate to Amazon Bedrock → Knowledge Bases
- Click "Create"
- Choose "Connect to data source"
- Select Amazon S3
- Provide bucket name
- Choose embedding model: Titan Text Embeddings v2
- Choose vector store: Amazon OpenSearch Serverless
- Configure chunking (default ~300 tokens)
- Create Knowledge Base
- Sync data source to ingest documents

## Setup

Most setup is done by Infra lead. Your work focuses on document management and testing.

1. **Get AWS access** from Infra lead
   - S3 bucket name
   - Bedrock Knowledge Base ID
   - IAM permissions for uploads

2. **Clone repository**
   ```bash
   cd rag-pipeline
   ```

3. **Install dependencies for scripts**
   ```bash
   pip install boto3
   ```

4. **Configure AWS credentials**
   ```bash
   aws configure
   # Or use environment variables
   export AWS_REGION=us-east-1
   ```

## Development

### Project Structure
```
rag-pipeline/
├── lambda/                     # Optional custom processing
│   ├── document_processor/
│   │   ├── handler.py
│   │   └── requirements.txt
│   └── ingestion_trigger/
├── scripts/
│   ├── upload_documents.py    # Bulk upload to S3
│   ├── test_retrieval.py      # Test KB queries
│   └── monitor_ingestion.py   # Check ingestion status
├── documents/                  # Sample docs for testing
│   └── README.md
└── config/
    └── kb_config.json         # Knowledge Base configuration
```

### Document Preparation

Your main work is preparing documents for ingestion.

**Document types:**
- Clinical guidelines (PDFs)
- Treatment protocols
- Medical reference documents
- Hospital policies

**Best practices:**
- Use searchable PDFs (not scanned images)
- Clean formatting (remove unnecessary headers/footers)
- Organize by category in S3 folders
- Use consistent naming conventions

**S3 organization:**
```
s3://capstone-clinical-documents/
├── guidelines/
│   ├── diabetes_treatment_2024.pdf
│   └── sepsis_protocol_2024.pdf
├── protocols/
│   └── medication_administration.pdf
└── references/
    └── drug_interactions_guide.pdf
```

### Uploading Documents

**Manual upload:**
1. Navigate to S3 bucket in AWS Console
2. Upload PDFs to appropriate folder
3. Bedrock KB syncs automatically (based on schedule)

**Bulk upload script:**
```python
# scripts/upload_documents.py
import boto3
from pathlib import Path

s3 = boto3.client('s3')
bucket = 'capstone-clinical-documents'

for file in Path('documents/').glob('*.pdf'):
    s3.upload_file(str(file), bucket, f'guidelines/{file.name}')
    print(f'Uploaded {file.name}')
```

### Testing Retrieval Quality

Create test queries to validate retrieval:

```python
# scripts/test_retrieval.py
import boto3

bedrock = boto3.client('bedrock-agent-runtime')

test_queries = [
    "What are the signs of sepsis?",
    "What is the diabetes treatment protocol?",
    "What medications should not be mixed?"
]

for query in test_queries:
    response = bedrock.retrieve(
        knowledgeBaseId='XXXXXXXXXX',
        retrievalQuery={'text': query}
    )
    print(f"\nQuery: {query}")
    print(f"Results: {len(response['retrievalResults'])}")
    for result in response['retrievalResults'][:3]:
        print(f"  - {result['content']['text'][:100]}...")
```

**Quality metrics:**
- Are relevant documents returned?
- Are top results actually relevant?
- Do queries cover all document types?

**Tuning retrieval:**
If results are poor:
1. Adjust chunking size (coordinate with Infra lead)
2. Improve document formatting
3. Add more relevant documents
4. Refine query phrasing in LLM Orchestrator

## Retrieval Test Results

Query 1: “What are the signs of sepsis?”
- No results returned.
- Source details = 0.
- Expected behavior (no sepsis document in KB).

Query 2: “What is the diabetes treatment protocol?”
- Successfully retrieved relevant chunk.
- Generated accurate grounded response.
- Source chunk correctly referenced diabetes_management_protocol.md.

Query 3: “What medications should not be mixed?”
- Retrieved medication allergy protocol.
- No explicit interaction list found.
- Model correctly stated insufficient information.

Conclusion:
Retrieval pipeline is functioning correctly with grounded responses. Quality depends on available documents.

### Monitoring Ingestion

```python
# scripts/monitor_ingestion.py
import boto3

bedrock = boto3.client('bedrock-agent')

response = bedrock.get_data_source(
    knowledgeBaseId='XXXXXXXXXX',
    dataSourceId='YYYYYYYYYY'
)

print(f"Status: {response['dataSource']['status']}")
print(f"Last sync: {response['dataSource']['updatedAt']}")
```
### Embedding Model Options (Titan)

- Titan Text Embeddings v2 (currently used)
- Titan Text Embeddings v1 (older, not used)
- Titan Multimodal (Multimedia, not used)

### Chunking Strategy

Bedrock Knowledge Base automatically chunks documents. Configuration options:
- **Fixed size:** 300 tokens (default)
- **Semantic:** Break at paragraph boundaries
- **Hierarchical:** Preserve document structure

Start with default, tune based on retrieval quality. Coordinate changes with Infra lead.

### Complete Workflow

```bash
# 1. Prepare documents locally
cd rag-pipeline/documents/
# ... add clinical PDFs

# 2. Run upload script
python scripts/upload_documents.py

# 3. Monitor ingestion
python scripts/monitor_ingestion.py

# 4. Test retrieval
python scripts/test_retrieval.py

# 5. Share KB ID with LLM Orchestrator team
echo "BEDROCK_KB_ID=XXXXXXXXXX"
```

## Q&A

**Q: What format should documents be in?**
A: Searchable PDFs work best. Avoid scanned images without OCR.

**Q: How long does ingestion take?**
A: Depends on sync schedule (hourly, daily, or manual). Small batches usually process within minutes.

**Q: Document not showing up in retrieval?**
A: Check:
- Ingestion status in AWS Console
- PDF is searchable (not scanned)
- File permissions in S3
- Sync schedule has run

**Q: Retrieval quality is poor?**
A: Try:
- Adjust chunking size (coordinate with Infra)
- Improve document formatting
- Add more relevant documents
- Check if queries are too vague

**Q: Do I need to write Lambda functions?**
A: Not required for basic setup. Bedrock KB handles ingestion automatically. Only needed for custom preprocessing.

**Q: How do I organize documents in S3?**
A: Use folders by category (guidelines/, protocols/, references/). Makes management easier.

**Q: Can I delete or update documents?**
A: Yes. Delete from S3 and re-sync. KB will update automatically.

**Q: How do I know if a document was ingested successfully?**
A: Use monitor_ingestion.py script or check AWS Console for sync status.

## Costs & Pricing

## 1. Ingestion Costs

Ingestion involves:
- Parsing documents
- Chunking
- Generating embeddings

Costs are based on:
- Embedding model pricing (Titan Text Embeddings v2)
- Number of tokens processed
- OpenSearch Serverless storage usage

Pricing reference:
https://aws.amazon.com/bedrock/pricing/

## 2. Query Costs

Querying the Knowledge Base involves:
- Retrieve API call (vector search)
- Optional Generate step (LLM response generation)

Costs include:
- Retrieval request pricing
- LLM inference pricing (e.g., Claude Sonnet 4.5)
- Token usage (input + output tokens)

## 3. Storage Costs

- OpenSearch Serverless storage charges
- S3 storage charges

## Cost Considerations
- Larger chunk sizes increase embedding cost
- More frequent sync increases ingestion cost
- Larger LLM models (e.g., Opus vs Sonnet) increase query cost