import numpy as np
from typing import List, Optional, Dict, Any, Literal, Set
from typeguard import typechecked
from pathlib import Path

from debugger import debugger
from Auxiliary.constant import ST_MODEL_DIR
import Auxiliary.dataType as dt

# Global variables for lazy loading
SentenceTransformer = None
cosine_similarity = None

"""
General: 'all-MiniLM-L6-v2'
Try: 'Qwen/Qwen3-Embedding-8B'
"""

@typechecked
def _load_dependencies():
    """Lazy load dependencies"""
    global SentenceTransformer, cosine_similarity
    if SentenceTransformer is None:
        debugger.info("Loading SentenceTransformer...")
        from sentence_transformers import SentenceTransformer as ST
        SentenceTransformer = ST
    if cosine_similarity is None:
        debugger.info("Loading cosine_similarity...")
        from sklearn.metrics.pairwise import cosine_similarity as cs
        cosine_similarity = cs

@typechecked
class CodeRetriever:
    def __init__(self):
        debugger.info("Initializing SentenceTransformer model...")
        # self.model = SentenceTransformer('all-MiniLM-L6-v2', cache_folder=ST_CACHE_DIR)
        _load_dependencies()
        local_model_path = str(Path(ST_MODEL_DIR) / 'local_all-MiniLM-L6-v2')
        self.model = SentenceTransformer(local_model_path)
        self.sentence_embed: Optional[np.ndarray] = None
        self.phrase_embed: Optional[np.ndarray] = None
        debugger.info("SentenceTransformer Model initialized successfully.")

    def encodeQuery(self, know_dict: dt.KnowledgeDict) -> None:
        debugger.info("[encodeQuery] Computing new embeddings for concepts...")
        sentences: List[str] = know_dict["sentence_lv_keys"]
        phrases: List[str] = know_dict["phrase_lv_keys"]

        self.sentence_embed = self.model.encode(sentences, show_progress_bar=True)
        self.phrase_embed = self.model.encode(phrases, show_progress_bar=True)

        debugger.info(f"[encodeQuery] Computed embeddings shape:\nSentence: {self.sentence_embed.shape}\nPhrase: {self.phrase_embed.shape}")

    def loadEmbeddings(self, know_folder_path: str) -> None:
        sen_path = Path(know_folder_path, 'sentence_embeddings.npy')
        phrase_path = Path(know_folder_path, 'phrase_embeddings.npy')
        self.sentence_embed = np.load(sen_path)
        self.phrase_embed = np.load(phrase_path)

    def saveEmbeddings(self, know_folder_path: str) -> None:
        if self.sentence_embed is None or self.phrase_embed is None:
            raise ValueError("Embeddings not computed yet.")
        sen_path = Path(know_folder_path, 'sentence_embeddings.npy')
        phrase_path = Path(know_folder_path, 'phrase_embeddings.npy')
        np.save(sen_path, self.sentence_embed)
        np.save(phrase_path, self.phrase_embed)
        debugger.info(f"[saveEmbeddings] Saved sentence embeddings to {sen_path} and phrase embeddings to {phrase_path}")

    def retrieveForSentence(self, sentence: str, know_dict: dt.KnowledgeDict, top_n: int) -> List[str]:
        # Semantic search on captions
        query_embedding = self.model.encode([sentence], show_progress_bar=True)[0]
        sim_scores = cosine_similarity([query_embedding], self.sentence_embed)[0]
        # Get top candidates
        semantic_candidates = np.argsort(-sim_scores)
        
        # Filter filenames
        filtered_filenames: List[str] = []
        filenames_set: Set[str] = set()
        for idx in semantic_candidates:
            sen_key: str = know_dict['sentence_lv_keys'][idx]  # Get the sentence key
            sen_know_dict_idx: List[dt.KnowledgeDictIdx] = know_dict['sentence_lv'][sen_key]
            for skdi in sen_know_dict_idx:
                if skdi['filename'] not in filenames_set:
                    filtered_filenames.append(skdi['filename'])
                    filenames_set.add(skdi['filename'])
                    debugger.info(f"""[CodeRetriever.retrieveForSentence] Checking candidate "{skdi['filename']}: The score is {sim_scores[idx]:.4f}""")
                if len(filtered_filenames) >= top_n:
                    break
            if len(filtered_filenames) >= top_n:
                break

        return filtered_filenames

    def retrieveForPhrase(self, keywords: List[str], know_dict: dt.KnowledgeDict, top_n: int) -> List[str]:
        # Semantic search on keywords
        keywords_embeddings = self.model.encode(keywords, show_progress_bar=True)
        filtered_filenames: List[str] = []
        filenames_set: Set[str] = set()
        threshold: int = top_n * len(keywords)

        for i, kw in enumerate(keywords):
            # Keep two-dimensional shape of query_embedding
            query_embedding = keywords_embeddings[i:i+1]
            sim_scores = cosine_similarity(query_embedding, self.phrase_embed)[0]
            # Get top candidates
            semantic_candidates = np.argsort(-sim_scores)

            # Filter filenames
            for idx in semantic_candidates:
                phr_key: str = know_dict["phrase_lv_keys"][idx]  # Get the phrase key
                phr_know_dict_idx: List[dt.KnowledgeDictIdx] = know_dict["phrase_lv"][phr_key]
                for pkdi in phr_know_dict_idx:
                    if pkdi['filename'] not in filenames_set:
                        filtered_filenames.append(pkdi['filename'])
                        filenames_set.add(pkdi['filename'])
                        debugger.info(f"""[CodeRetriever.retrieveForPhrase] Checking candidate "{pkdi['filename']}" for keyword "{kw}": The score is {sim_scores[idx]:.4f}""")
                    if len(filtered_filenames) >= threshold:
                        break
                if len(filtered_filenames) >= threshold:
                    break

        return filtered_filenames