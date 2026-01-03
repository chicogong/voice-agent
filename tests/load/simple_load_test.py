#!/usr/bin/env python3
"""
Simple load testing script using asyncio and aiohttp.

Usage:
    python tests/load/simple_load_test.py --users 10 --duration 60
    python tests/load/simple_load_test.py --url http://localhost:8000 --users 50 --duration 300
"""

import asyncio
import aiohttp
import argparse
import time
import json
from datetime import datetime
from collections import defaultdict
import sys


class LoadTester:
    """Simple load tester for Voice Agent API."""

    def __init__(self, base_url: str, num_users: int, duration: int):
        self.base_url = base_url.rstrip('/')
        self.num_users = num_users
        self.duration = duration
        self.results = defaultdict(list)
        self.errors = []
        self.start_time = None
        self.end_time = None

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

    async def health_check(self, session):
        """Test health endpoint."""
        start = time.time()
        try:
            async with session.get(f'{self.base_url}/health') as response:
                await response.text()
                duration = (time.time() - start) * 1000  # ms
                self.results['health'].append({
                    'duration': duration,
                    'status': response.status,
                    'success': response.status == 200
                })
                return response.status == 200
        except Exception as e:
            self.errors.append(f"Health check error: {e}")
            return False

    async def chat_request(self, session, message: str, session_id: str = None):
        """Test chat endpoint."""
        start = time.time()
        try:
            payload = {
                "message": message,
                "session_id": session_id
            }

            async with session.post(
                f'{self.base_url}/chat',
                json=payload
            ) as response:
                data = await response.json()
                duration = (time.time() - start) * 1000  # ms

                self.results['chat'].append({
                    'duration': duration,
                    'status': response.status,
                    'success': response.status == 200 and 'response' in data
                })

                return data.get('session_id')

        except Exception as e:
            self.errors.append(f"Chat request error: {e}")
            return None

    async def tts_request(self, session, text: str):
        """Test TTS endpoint."""
        start = time.time()
        try:
            payload = {
                "text": text,
                "voice": "alloy",
                "speed": 1.0
            }

            async with session.post(
                f'{self.base_url}/audio/synthesize',
                json=payload
            ) as response:
                await response.read()
                duration = (time.time() - start) * 1000  # ms

                self.results['tts'].append({
                    'duration': duration,
                    'status': response.status,
                    'success': response.status == 200
                })

        except Exception as e:
            self.errors.append(f"TTS request error: {e}")

    async def user_session(self, session, user_id: int):
        """Simulate a user session."""
        import random

        session_id = None
        end_time = self.start_time + self.duration

        while time.time() < end_time:
            # Random action
            action = random.choices(
                ['health', 'chat', 'tts'],
                weights=[0.6, 0.3, 0.1]
            )[0]

            if action == 'health':
                await self.health_check(session)
            elif action == 'chat':
                message = random.choice(self.test_messages)
                session_id = await self.chat_request(session, message, session_id)
            elif action == 'tts':
                text = random.choice(self.test_messages[:4])
                await self.tts_request(session, text)

            # Random sleep between 1-3 seconds
            await asyncio.sleep(random.uniform(1, 3))

    async def run(self):
        """Run the load test."""
        print(f"🚀 Starting load test...")
        print(f"📍 Target: {self.base_url}")
        print(f"👥 Users: {self.num_users}")
        print(f"⏱️  Duration: {self.duration}s")
        print()

        # Check if service is up
        async with aiohttp.ClientSession() as session:
            if not await self.health_check(session):
                print("❌ Service is not healthy. Aborting.")
                return

        print("✅ Service is healthy, starting test...")
        print()

        self.start_time = time.time()

        # Create connector with connection pooling
        connector = aiohttp.TCPConnector(limit=self.num_users * 2)

        async with aiohttp.ClientSession(connector=connector) as session:
            # Create user tasks
            tasks = [
                self.user_session(session, i)
                for i in range(self.num_users)
            ]

            # Run all user sessions
            await asyncio.gather(*tasks)

        self.end_time = time.time()

        # Print results
        self.print_results()

    def print_results(self):
        """Print test results."""
        total_duration = self.end_time - self.start_time

        print()
        print("=" * 60)
        print("LOAD TEST RESULTS")
        print("=" * 60)
        print(f"Test Duration: {total_duration:.2f}s")
        print(f"Users: {self.num_users}")
        print()

        # Per-endpoint stats
        for endpoint, results in self.results.items():
            if not results:
                continue

            durations = [r['duration'] for r in results]
            successes = [r for r in results if r['success']]
            failures = [r for r in results if not r['success']]

            total_requests = len(results)
            success_count = len(successes)
            failure_count = len(failures)
            success_rate = (success_count / total_requests * 100) if total_requests > 0 else 0

            avg_duration = sum(durations) / len(durations) if durations else 0
            min_duration = min(durations) if durations else 0
            max_duration = max(durations) if durations else 0

            # Calculate percentiles
            sorted_durations = sorted(durations)
            p50_idx = int(len(sorted_durations) * 0.50)
            p95_idx = int(len(sorted_durations) * 0.95)
            p99_idx = int(len(sorted_durations) * 0.99)

            p50 = sorted_durations[p50_idx] if sorted_durations else 0
            p95 = sorted_durations[p95_idx] if sorted_durations else 0
            p99 = sorted_durations[p99_idx] if sorted_durations else 0

            rps = total_requests / total_duration if total_duration > 0 else 0

            print(f"Endpoint: /{endpoint}")
            print(f"  Total Requests: {total_requests}")
            print(f"  Success: {success_count} ({success_rate:.2f}%)")
            print(f"  Failures: {failure_count}")
            print(f"  Requests/sec: {rps:.2f}")
            print(f"  Response Time:")
            print(f"    Average: {avg_duration:.2f}ms")
            print(f"    Min: {min_duration:.2f}ms")
            print(f"    Max: {max_duration:.2f}ms")
            print(f"    P50: {p50:.2f}ms")
            print(f"    P95: {p95:.2f}ms")
            print(f"    P99: {p99:.2f}ms")
            print()

        # Overall stats
        total_requests = sum(len(results) for results in self.results.values())
        total_successes = sum(
            len([r for r in results if r['success']])
            for results in self.results.values()
        )
        overall_success_rate = (total_successes / total_requests * 100) if total_requests > 0 else 0
        overall_rps = total_requests / total_duration if total_duration > 0 else 0

        print("Overall:")
        print(f"  Total Requests: {total_requests}")
        print(f"  Success Rate: {overall_success_rate:.2f}%")
        print(f"  Requests/sec: {overall_rps:.2f}")
        print(f"  Total Errors: {len(self.errors)}")
        print()

        # Show errors
        if self.errors:
            print("Errors:")
            for error in self.errors[:10]:  # Show first 10 errors
                print(f"  - {error}")
            if len(self.errors) > 10:
                print(f"  ... and {len(self.errors) - 10} more errors")
            print()

        print("=" * 60)

        # Exit with error code if failure rate > 5%
        if overall_success_rate < 95:
            print("⚠️  WARNING: High failure rate detected!")
            sys.exit(1)
        else:
            print("✅ Test completed successfully!")


def main():
    parser = argparse.ArgumentParser(description='Simple load testing for Voice Agent API')
    parser.add_argument(
        '--url',
        default='http://localhost:8000',
        help='Base URL of the API (default: http://localhost:8000)'
    )
    parser.add_argument(
        '--users',
        type=int,
        default=10,
        help='Number of concurrent users (default: 10)'
    )
    parser.add_argument(
        '--duration',
        type=int,
        default=60,
        help='Test duration in seconds (default: 60)'
    )

    args = parser.parse_args()

    # Run the load test
    tester = LoadTester(args.url, args.users, args.duration)

    try:
        asyncio.run(tester.run())
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted by user")
        sys.exit(1)


if __name__ == '__main__':
    main()
