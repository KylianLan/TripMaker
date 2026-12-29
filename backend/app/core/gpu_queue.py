import asyncio

# Protect NVIDIA GTX 1060 VRAM by serializing Ollama inference calls
gpu_semaphore = asyncio.Semaphore(1)
