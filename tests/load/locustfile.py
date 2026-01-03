"""
Load testing for Voice Agent API using Locust.

Run with:
    locust -f tests/load/locustfile.py --host=http://localhost:8000

Web UI:
    http://localhost:8089
"""

from locust import HttpUser, task, between, events
import json
import random
import time
from datetime import datetime


class VoiceAgentUser(HttpUser):
    """Simulates a user interacting with the Voice Agent API."""

    # Wait between 1 and 3 seconds between tasks
    wait_time = between(1, 3)

    def on_start(self):
        """Called when a user starts."""
        self.session_id = None
        self.test_messages = [
            "Hello, how are you?",
            "What's the weather like today?",
            "Tell me a joke.",
            "What can you help me with?",
            "Explain quantum computing.",
            "Write a short poem.",
            "What's 2+2?",
            "Thank you!",
        ]

    @task(10)
    def health_check(self):
        """Test health endpoint (frequent)."""
        with self.client.get(
            "/health",
            catch_response=True,
            name="/health"
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "healthy":
                    response.success()
                else:
                    response.failure(f"Unhealthy status: {data.get('status')}")
            else:
                response.failure(f"Status code: {response.status_code}")

    @task(5)
    def chat_request(self):
        """Test chat endpoint."""
        message = random.choice(self.test_messages)

        payload = {
            "message": message,
            "session_id": self.session_id
        }

        with self.client.post(
            "/chat",
            json=payload,
            catch_response=True,
            name="/chat"
        ) as response:
            if response.status_code == 200:
                data = response.json()
                # Save session ID for subsequent requests
                if "session_id" in data:
                    self.session_id = data["session_id"]

                if "response" in data:
                    response.success()
                else:
                    response.failure("No response in data")
            else:
                response.failure(f"Status code: {response.status_code}")

    @task(2)
    def tts_request(self):
        """Test TTS endpoint."""
        text = random.choice([
            "Hello world",
            "This is a test",
            "Good morning",
            "How are you doing?"
        ])

        payload = {
            "text": text,
            "voice": "alloy",
            "speed": 1.0
        }

        with self.client.post(
            "/audio/synthesize",
            json=payload,
            catch_response=True,
            name="/audio/synthesize"
        ) as response:
            if response.status_code == 200:
                # Check if we got audio data
                if len(response.content) > 0:
                    response.success()
                else:
                    response.failure("Empty audio response")
            else:
                response.failure(f"Status code: {response.status_code}")

    @task(1)
    def metrics_endpoint(self):
        """Test metrics endpoint."""
        with self.client.get(
            "/metrics",
            catch_response=True,
            name="/metrics"
        ) as response:
            if response.status_code == 200:
                if "voice_agent" in response.text:
                    response.success()
                else:
                    response.failure("No metrics found")
            else:
                response.failure(f"Status code: {response.status_code}")


class StressTestUser(VoiceAgentUser):
    """High-frequency stress testing user."""

    wait_time = between(0.1, 0.5)  # Much faster requests

    @task(20)
    def rapid_health_check(self):
        """Rapid health checks to test endpoint resilience."""
        super().health_check()

    @task(10)
    def rapid_chat(self):
        """Rapid chat requests."""
        super().chat_request()


class SpikeTestUser(VoiceAgentUser):
    """User for spike testing - sudden traffic burst."""

    wait_time = between(0, 0.1)  # Almost no wait time

    @task
    def spike_chat(self):
        """Send chat requests as fast as possible."""
        super().chat_request()


# Custom event handlers for detailed logging
@events.request.add_listener
def on_request(request_type, name, response_time, response_length, exception, **kwargs):
    """Log slow requests."""
    if response_time > 2000:  # > 2 seconds
        print(f"⚠️  Slow request: {name} took {response_time}ms")


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Called when the test starts."""
    print(f"🚀 Load test started at {datetime.now()}")
    print(f"📍 Target host: {environment.host}")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Called when the test stops."""
    print(f"🏁 Load test finished at {datetime.now()}")

    # Print summary
    stats = environment.stats
    print("\n" + "="*60)
    print("LOAD TEST SUMMARY")
    print("="*60)
    print(f"Total requests: {stats.total.num_requests}")
    print(f"Total failures: {stats.total.num_failures}")
    print(f"Average response time: {stats.total.avg_response_time:.2f}ms")
    print(f"Min response time: {stats.total.min_response_time:.2f}ms")
    print(f"Max response time: {stats.total.max_response_time:.2f}ms")
    print(f"Requests per second: {stats.total.total_rps:.2f}")
    print(f"Failure rate: {stats.total.fail_ratio * 100:.2f}%")
    print("="*60)
