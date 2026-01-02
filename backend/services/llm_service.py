from anthropic import Anthropic
from typing import List, Dict
import logging
from backend.config import settings

logger = logging.getLogger(__name__)


class LLMService:
    """Service for interacting with Large Language Models."""

    def __init__(self):
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self.max_tokens = settings.max_tokens

        if self.provider == "anthropic":
            self.client = Anthropic(api_key=settings.anthropic_api_key)
        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")

        self.conversation_history: List[Dict[str, str]] = []

    async def chat(self, user_message: str) -> str:
        """
        Send a message to the LLM and get a response.

        Args:
            user_message: The user's input message

        Returns:
            The LLM's response text
        """
        try:
            # Add user message to history
            self.conversation_history.append({
                "role": "user",
                "content": user_message
            })

            if self.provider == "anthropic":
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    messages=self.conversation_history
                )
                assistant_message = response.content[0].text

                # Add assistant response to history
                self.conversation_history.append({
                    "role": "assistant",
                    "content": assistant_message
                })

                logger.info(f"LLM response: {assistant_message}")
                return assistant_message

        except Exception as e:
            logger.error(f"Error during LLM chat: {e}")
            return "I'm sorry, I encountered an error processing your request."

    def reset_conversation(self):
        """Reset the conversation history."""
        self.conversation_history = []
        logger.info("Conversation history reset")

    def get_conversation_history(self) -> List[Dict[str, str]]:
        """Get the current conversation history."""
        return self.conversation_history


# Global instance
llm_service = LLMService()
