"""Ingestion: parse raw source documents into structured markdown with frontmatter."""
from .loaders import load_parsed_corpus, load_legislation_xml, load_govuk_html, load_bailii_html

__all__ = ["load_parsed_corpus", "load_legislation_xml", "load_govuk_html", "load_bailii_html"]
