"""Ollama client with HTTP and CLI fallback support."""

import asyncio
import subprocess
import json
from typing import Dict, Any, Optional, List
import httpx
from app.config import settings
from app.utils.logger import logger, performance_logger


class OllamaClient:
    """Client for interacting with Ollama models via HTTP or CLI."""

    def __init__(self):
        self.http_client: Optional[httpx.AsyncClient] = None
        self.available_models: List[str] = []
        self._last_error: Optional[str] = None

    async def initialize(self):
        """Initialize the Ollama client."""
        # Use longer timeout for LLM generation - they can take time
        self.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                connect=5.0,      # Connection timeout
                read=120.0,       # Read timeout - 2 minutes for LLM generation
                write=5.0,        # Write timeout
                pool=5.0          # Pool timeout
            )
        )
        await self.check_available_models()

    async def close(self):
        """Close the HTTP client."""
        if self.http_client:
            await self.http_client.aclose()

    async def check_available_models(self) -> List[str]:
        """
        Check which models are available locally.

        Returns:
            List of available model names
        """
        try:
            # Try HTTP endpoint first
            response = await self.http_client.get("http://localhost:11434/api/tags")
            if response.status_code == 200:
                data = response.json()
                self.available_models = [model["name"] for model in data.get("models", [])]
                logger.info(f"Available Ollama models: {self.available_models}")
                return self.available_models
        except Exception as e:
            logger.debug(f"HTTP model check failed: {e}")

        # Fall back to CLI
        try:
            result = await self._run_cli_command(["ollama", "list"])
            if result:
                # Parse CLI output
                lines = result.strip().split("\n")
                if len(lines) > 1:  # Skip header line
                    self.available_models = []
                    for line in lines[1:]:
                        parts = line.split()
                        if parts:
                            self.available_models.append(parts[0])
                    logger.info(f"Available Ollama models (via CLI): {self.available_models}")
                    return self.available_models
        except Exception as e:
            logger.warning(f"Failed to check available models: {e}")

        return []

    async def generate(
        self,
        prompt: str,
        model: str,
        temperature: float = 0.1,
        max_tokens: int = 2000,
        stream: bool = False
    ) -> str:
        """
        Generate text using Ollama model.

        Args:
            prompt: Input prompt
            model: Model name
            temperature: Generation temperature
            max_tokens: Maximum tokens to generate
            stream: Whether to stream response

        Returns:
            Generated text
        """
        # Log performance
        import time
        start_time = time.time()

        try:
            # Try HTTP first
            result = await self._generate_http(prompt, model, temperature, max_tokens, stream)

            # Log performance
            duration = time.time() - start_time
            if performance_logger:
                performance_logger.info(f"Ollama generation: model={model}, duration={duration:.2f}s, method=HTTP")

            return result

        except Exception as http_error:
            logger.debug(f"HTTP generation failed: {http_error}")
            self._last_error = str(http_error)

            # Fall back to CLI
            try:
                result = await self._generate_cli(prompt, model)

                # Log performance
                duration = time.time() - start_time
                if performance_logger:
                    performance_logger.info(f"Ollama generation: model={model}, duration={duration:.2f}s, method=CLI")

                return result

            except Exception as cli_error:
                logger.error(f"Both HTTP and CLI generation failed. HTTP: {http_error}, CLI: {cli_error}")
                self._last_error = str(cli_error)
                raise Exception(f"Generation failed: {self._last_error}")

    async def _generate_http(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
        stream: bool
    ) -> str:
        """Generate text using HTTP API."""
        payload = {
            "model": model,
            "prompt": prompt,
            "temperature": temperature,
            "num_predict": max_tokens,
            "stream": stream
        }

        response = await self.http_client.post(
            settings.OLLAMA_HTTP_URL,
            json=payload
        )
        response.raise_for_status()

        if stream:
            # Handle streaming response
            full_response = ""
            async for line in response.aiter_lines():
                if line:
                    try:
                        chunk = json.loads(line)
                        if "response" in chunk:
                            full_response += chunk["response"]
                    except json.JSONDecodeError:
                        continue
            return full_response
        else:
            data = response.json()
            return self._extract_response(data)

    async def _generate_cli(self, prompt: str, model: str) -> str:
        """Generate text using CLI fallback."""
        command = ["ollama", "run", model]
        result = await self._run_cli_command(command, input_text=prompt)
        return result.strip() if result else ""

    def _extract_response(self, data: Dict[str, Any]) -> str:
        """Extract response text from various Ollama response formats."""
        # Try different response formats
        if isinstance(data, dict):
            # Standard format
            if "response" in data:
                return data["response"]

            # Alternative formats
            for key in ["output", "text", "result", "content"]:
                if key in data:
                    return data[key]

            # Chat format
            if "choices" in data and data["choices"]:
                choice = data["choices"][0]
                if isinstance(choice, dict):
                    if "message" in choice and "content" in choice["message"]:
                        return choice["message"]["content"]
                    if "text" in choice:
                        return choice["text"]

            # If we can't find a standard format, return JSON
            return json.dumps(data, ensure_ascii=False)

        return str(data)

    async def _run_cli_command(
        self,
        command: List[str],
        input_text: Optional[str] = None
    ) -> str:
        """Run CLI command asynchronously."""
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE if input_text else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            if input_text:
                stdout, stderr = await process.communicate(input_text.encode())
            else:
                stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode("utf-8", errors="ignore")
                raise Exception(f"CLI command failed: {error_msg}")

            return stdout.decode("utf-8", errors="ignore")

        except Exception as e:
            logger.error(f"CLI command execution failed: {e}")
            raise

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> str:
        """
        Chat completion using Ollama model.

        Args:
            messages: List of message dictionaries with 'role' and 'content'
            model: Model name
            temperature: Generation temperature
            max_tokens: Maximum tokens to generate

        Returns:
            Generated response
        """
        try:
            # Try HTTP chat endpoint
            payload = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "options": {
                    "num_predict": max_tokens
                }
            }

            response = await self.http_client.post(
                settings.OLLAMA_CHAT_URL,
                json=payload
            )
            response.raise_for_status()

            data = response.json()
            if "message" in data and "content" in data["message"]:
                return data["message"]["content"]
            return self._extract_response(data)

        except Exception as e:
            logger.debug(f"Chat API failed, falling back to generate: {e}")

            # Fall back to generate API with formatted prompt
            prompt = self._format_chat_prompt(messages)
            return await self.generate(prompt, model, temperature, max_tokens)

    def _format_chat_prompt(self, messages: List[Dict[str, str]]) -> str:
        """Format chat messages into a single prompt."""
        formatted_parts = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                formatted_parts.append(f"System: {content}")
            elif role == "assistant":
                formatted_parts.append(f"Assistant: {content}")
            else:
                formatted_parts.append(f"User: {content}")

        # Add prompt for assistant to respond
        formatted_parts.append("Assistant:")

        return "\n\n".join(formatted_parts)

    async def pull_model(self, model_name: str) -> bool:
        """
        Pull a model from Ollama registry.

        Args:
            model_name: Name of the model to pull

        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Pulling model: {model_name}")
            result = await self._run_cli_command(["ollama", "pull", model_name])
            logger.info(f"Successfully pulled model: {model_name}")
            await self.check_available_models()  # Refresh available models
            return True
        except Exception as e:
            logger.error(f"Failed to pull model {model_name}: {e}")
            return False


# Global Ollama client instance
ollama_client = OllamaClient()