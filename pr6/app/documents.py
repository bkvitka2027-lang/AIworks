import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DOCS_DIR = Path(__file__).parent.parent / "docs"

CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "600"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))


@dataclass
class Chunk:
    text: str
    source: str
    metadata: dict = field(default_factory=dict)


def parse_front_matter(raw: str) -> tuple[dict, str]:
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, raw
    metadata: dict = {}
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            body = "\n".join(lines[i + 1:]).lstrip("\n")
            return metadata, body
        if ":" in line:
            key, _, value = line.partition(":")
            metadata[key.strip()] = value.strip()
    return {}, raw


def load_documents(docs_dir: Path = DOCS_DIR) -> list[tuple[str, dict, str]]:
    documents = []
    for path in sorted(docs_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        metadata, body = parse_front_matter(path.read_text(encoding="utf-8"))
        documents.append((path.name, metadata, body))
    return documents


def split(text: str, source: str, metadata: dict) -> list[Chunk]:
    if not text.strip():
        return []

    title = metadata.get("title", source)
    chunks = []

    sections = re.split(r'\n(?=#{1,3} )', text)
    
    for section in sections:
        section = section.strip()
        if not section:
            continue
            
        lines = section.split('\n')
        header = ""
        if lines[0].startswith('#'):
            header = lines[0].lstrip('#').strip()
            
        context_prefix = f"Документ: {title}. Розділ: {header}.\n" if header else f"Документ: {title}.\n"
        
        if len(section) <= CHUNK_SIZE:
            chunk_meta = dict(metadata)
            chunk_meta["section"] = header
            chunks.append(Chunk(
                text=context_prefix + section,
                source=source,
                metadata=chunk_meta
            ))
        else:
            start = 0
            while start < len(section):
                end = start + CHUNK_SIZE
                part = section[start:end]
                
                chunk_meta = dict(metadata)
                chunk_meta["section"] = header
                
                chunks.append(Chunk(
                    text=context_prefix + part,
                    source=source,
                    metadata=chunk_meta
                ))
                start += CHUNK_SIZE - CHUNK_OVERLAP
                
    return chunks


def load_chunks(docs_dir: Path = DOCS_DIR) -> list[Chunk]:
    chunks: list[Chunk] = []
    for source, metadata, body in load_documents(docs_dir):
        chunks.extend(split(body, source, metadata))
    return chunks