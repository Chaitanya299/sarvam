"""
Pinecone Vector Store Module
Manages vector embeddings for mental health knowledge base and user memory.
Provides RAG (Retrieval Augmented Generation) capabilities.
"""
import time
from typing import List, Dict, Any, Optional, Tuple
from sentence_transformers import SentenceTransformer
from pinecone import Pinecone, ServerlessSpec
import config


class PineconeVectorStore:
    """
    Pinecone vector database client for mental health knowledge base.
    Handles document indexing, similarity search, and RAG context retrieval.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        environment: Optional[str] = None,
        index_name: Optional[str] = None,
        dimension: Optional[int] = None,
        embedding_model: Optional[str] = None
    ):
        """
        Initialize Pinecone client and embedding model.
        
        Args:
            api_key: Pinecone API key (defaults to config)
            environment: Pinecone environment (defaults to config)
            index_name: Pinecone index name (defaults to config)
            dimension: Vector dimension (defaults to config)
            embedding_model: Sentence transformer model (defaults to config)
        """
        self.api_key = api_key or config.PINECONE_API_KEY
        self.environment = environment or config.PINECONE_ENVIRONMENT
        self.index_name = index_name or config.PINECONE_INDEX_NAME
        self.dimension = dimension or config.PINECONE_DIMENSION
        self.embedding_model_name = embedding_model or config.EMBEDDING_MODEL
        
        if not self.api_key:
            raise ValueError("PINECONE_API_KEY must be set in environment or config")
        
        # Initialize Pinecone
        self.pc = Pinecone(api_key=self.api_key)
        
        # Initialize embedding model
        print(f"Loading embedding model: {self.embedding_model_name}")
        self.embedding_model = SentenceTransformer(self.embedding_model_name)
        
        # Initialize or connect to index
        self.index = self._get_or_create_index()
    
    def _get_or_create_index(self):
        """
        Get existing index or create a new one if it doesn't exist.
        
        Returns:
            Pinecone index object
        """
        try:
            # Check if index exists
            existing_indexes = self.pc.list_indexes()
            index_names = [idx['name'] for idx in existing_indexes]
            
            if self.index_name not in index_names:
                print(f"Creating new Pinecone index: {self.index_name}")
                
                # Create serverless index
                self.pc.create_index(
                    name=self.index_name,
                    dimension=self.dimension,
                    metric="cosine",
                    spec=ServerlessSpec(
                        cloud="aws",
                        region=self.environment or "us-east-1"
                    )
                )
                
                # Wait for index to be ready
                time.sleep(5)
            
            # Connect to index
            return self.pc.Index(self.index_name)
            
        except Exception as e:
            print(f"Error getting/creating Pinecone index: {e}")
            raise
    
    def _generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding vector for text.
        
        Args:
            text: Text to embed
        
        Returns:
            Embedding vector
        """
        try:
            embedding = self.embedding_model.encode(text, convert_to_numpy=True)
            return embedding.tolist()
        except Exception as e:
            print(f"Error generating embedding: {e}")
            return [0.0] * self.dimension
    
    def upsert_document(
        self,
        doc_id: str,
        text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Insert or update a single document in the vector store.
        
        Args:
            doc_id: Unique document ID
            text: Document text content
            metadata: Additional metadata (category, source, etc.)
        
        Returns:
            True if successful, False otherwise
        """
        try:
            embedding = self._generate_embedding(text)
            
            # Prepare metadata
            doc_metadata = metadata or {}
            doc_metadata['text'] = text[:1000]  # Store truncated text in metadata
            doc_metadata['timestamp'] = time.time()
            
            # Upsert to Pinecone
            self.index.upsert(
                vectors=[(doc_id, embedding, doc_metadata)]
            )
            
            return True
            
        except Exception as e:
            print(f"Error upserting document: {e}")
            return False
    
    def upsert_documents(
        self,
        documents: List[Dict[str, Any]]
    ) -> Tuple[int, int]:
        """
        Insert or update multiple documents in batch.
        
        Args:
            documents: List of documents, each with 'id', 'text', and optional 'metadata'
            Example: [
                {
                    "id": "doc1",
                    "text": "Hospital appointment booking information...",
                    "metadata": {"category": "coping", "source": "manual"}
                }
            ]
        
        Returns:
            Tuple of (successful_count, failed_count)
        """
        successful = 0
        failed = 0
        
        # Process in batches of 100 (Pinecone limit)
        batch_size = 100
        
        for i in range(0, len(documents), batch_size):
            batch = documents[i:i + batch_size]
            vectors = []
            
            for doc in batch:
                try:
                    doc_id = doc.get('id')
                    text = doc.get('text', '')
                    metadata = doc.get('metadata', {})
                    
                    if not doc_id or not text:
                        failed += 1
                        continue
                    
                    embedding = self._generate_embedding(text)
                    
                    # Prepare metadata
                    doc_metadata = metadata.copy()
                    doc_metadata['text'] = text[:1000]
                    doc_metadata['timestamp'] = time.time()
                    
                    vectors.append((doc_id, embedding, doc_metadata))
                    successful += 1
                    
                except Exception as e:
                    print(f"Error processing document {doc.get('id', 'unknown')}: {e}")
                    failed += 1
            
            # Upsert batch
            if vectors:
                try:
                    self.index.upsert(vectors=vectors)
                except Exception as e:
                    print(f"Error upserting batch: {e}")
                    failed += len(vectors)
                    successful -= len(vectors)
        
        return successful, failed
    
    def query_similar(
        self,
        query_text: str,
        top_k: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Query for similar documents using semantic search.
        
        Args:
            query_text: Query text
            top_k: Number of results to return
            filter_metadata: Optional metadata filters
        
        Returns:
            List of matching documents with scores
            [
                {
                    "id": "doc1",
                    "score": 0.95,
                    "text": "Document content...",
                    "metadata": {...}
                }
            ]
        """
        try:
            # Generate query embedding
            query_embedding = self._generate_embedding(query_text)
            
            # Query Pinecone
            results = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=filter_metadata
            )
            
            # Format results
            documents = []
            for match in results.get('matches', []):
                doc = {
                    'id': match['id'],
                    'score': match['score'],
                    'text': match['metadata'].get('text', ''),
                    'metadata': {k: v for k, v in match['metadata'].items() if k != 'text'}
                }
                documents.append(doc)
            
            return documents
            
        except Exception as e:
            print(f"Error querying Pinecone: {e}")
            return []
    
    def delete_document(self, doc_id: str) -> bool:
        """
        Delete a document by ID.
        
        Args:
            doc_id: Document ID to delete
        
        Returns:
            True if successful, False otherwise
        """
        try:
            self.index.delete(ids=[doc_id])
            return True
        except Exception as e:
            print(f"Error deleting document: {e}")
            return False
    
    def get_index_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the Pinecone index.
        
        Returns:
            Dictionary with index statistics
        """
        try:
            stats = self.index.describe_index_stats()
            return stats
        except Exception as e:
            print(f"Error getting index stats: {e}")
            return {}


# Singleton instance for easy access
_vector_store_instance: Optional[PineconeVectorStore] = None


def get_vector_store() -> PineconeVectorStore:
    """
    Get or create singleton vector store instance.
    
    Returns:
        PineconeVectorStore instance
    """
    global _vector_store_instance
    
    if _vector_store_instance is None:
        _vector_store_instance = PineconeVectorStore()
    
    return _vector_store_instance


# Convenience functions
def init_pinecone() -> PineconeVectorStore:
    """
    Initialize Pinecone vector store.
    
    Returns:
        PineconeVectorStore instance
    """
    return get_vector_store()


def upsert_documents(documents: List[Dict[str, Any]]) -> Tuple[int, int]:
    """
    Upsert documents to Pinecone.
    
    Args:
        documents: List of documents to upsert
    
    Returns:
        Tuple of (successful_count, failed_count)
    """
    vector_store = get_vector_store()
    return vector_store.upsert_documents(documents)


def query_similar(query_text: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Query for similar documents.
    
    Args:
        query_text: Query text
        top_k: Number of results
    
    Returns:
        List of matching documents
    """
    vector_store = get_vector_store()
    return vector_store.query_similar(query_text, top_k)
