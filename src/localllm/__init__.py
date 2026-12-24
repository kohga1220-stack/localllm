"""localllm: a terminal assistant that runs two small GGUF models (about 5.7 GB in total) with llama.cpp,
or Neutrino-2 alone on its own runtime (--neutrino2).

The question is routed to a fixed pipeline: arithmetic, ordering logic, Japanese multiple choice, or free chat.
See README.md for the measured results and their conditions.
"""

__version__ = "0.2.0"
