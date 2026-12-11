# Import the standard LangChain document type.
from langchain_core.documents import Document
# Use the recommended recursive splitter for ordinary text.
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Split documents with a recursive character strategy.
def recursive_chunks(documents: list[Document], chunk_size: int, chunk_overlap: int) -> list[Document]:
    # Make sure overlap cannot equal or exceed chunk size.
    if chunk_size <= 0 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_size must be positive and chunk_overlap must be smaller")
    # Configure paragraph, line, word, then character boundaries in order.
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    # Split text and copy source metadata to each resulting chunk.
    return splitter.split_documents(documents)

# Split text into simple sentence-like pieces for the semantic experiment.
def _sentences(text: str) -> list[str]:
    # Keep the implementation dependency-free and preserve punctuation.
    import re
    # Split after sentence punctuation followed by whitespace.
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]

# Group adjacent sentences when their embedding vectors remain similar.
def semantic_chunks(documents: list[Document], embeddings, similarity_threshold: float = 0.72) -> list[Document]:
    # Start an empty output list for grouped semantic passages.
    output = []
    # Process one source document at a time to avoid crossing provenance boundaries.
    for document in documents:
        # Break the source text into sentence-sized candidates.
        sentences = _sentences(document.page_content)
        # Keep an empty or single-sentence document as one chunk.
        if len(sentences) < 2:
            output.append(Document(page_content=document.page_content, metadata=dict(document.metadata)))
            continue
        # Embed all candidate sentences with the same provider used by retrieval.
        vectors = embeddings.embed_documents(sentences)
        # Start the first semantic group with the first sentence.
        current_group = [sentences[0]]
        # Compare each sentence with the previous sentence in the source.
        for index in range(1, len(sentences)):
            # Import the dot-product helper only when this experiment is used.
            import math
            # Read the two neighboring sentence vectors.
            left = vectors[index - 1]
            right = vectors[index]
            # Compute vector lengths for cosine similarity.
            left_length = math.sqrt(sum(value * value for value in left))
            # Compute the right vector length for cosine similarity.
            right_length = math.sqrt(sum(value * value for value in right))
            # Avoid division by zero if a provider returns an empty vector.
            denominator = left_length * right_length
            # Treat two zero vectors as dissimilar so a boundary is visible.
            similarity = sum(a * b for a, b in zip(left, right)) / denominator if denominator else 0.0
            # Add related sentences to the current passage.
            if similarity >= similarity_threshold:
                current_group.append(sentences[index])
            # Start a new passage when the adjacent meaning changes enough.
            else:
                output.append(Document(page_content=" ".join(current_group), metadata=dict(document.metadata)))
                current_group = [sentences[index]]
        # Save the final group after the comparisons finish.
        output.append(Document(page_content=" ".join(current_group), metadata=dict(document.metadata)))
    # Return passages while retaining each source's metadata.
    return output

