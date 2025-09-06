import requests

def test_stream_real_time_progress_updates():
    base_url = "http://localhost:8000"
    url = f"{base_url}/progress/stream"
    headers = {
        "Accept": "text/event-stream"
    }

    try:
        with requests.get(url, headers=headers, stream=True, timeout=30) as response:
            assert response.status_code == 200, f"Expected status code 200, got {response.status_code}"
            # Check content type for SSE (Server Sent Events)
            content_type = response.headers.get("Content-Type", "")
            assert "text/event-stream" in content_type, f"Expected content-type text/event-stream, got {content_type}"

            # Read the streamed data chunks/events to verify real-time updates
            # Collect some events for validation
            lines_buffer = []
            max_events = 5
            event_count = 0

            for line_bytes in response.iter_lines():
                if line_bytes:  # non-empty line
                    line = line_bytes.decode('utf-8')
                    # Typically SSE sends lines starting with "data: "
                    if line.startswith("data:"):
                        data_payload = line[len("data:"):].strip()
                        assert data_payload, "Received empty data payload in stream"
                        lines_buffer.append(data_payload)
                        event_count += 1
                    # Break after receiving enough events to confirm streaming is working
                    if event_count >= max_events:
                        break

            assert event_count > 0, "No progress events received from stream"
    except requests.exceptions.Timeout:
        assert False, "Request timed out while streaming progress updates"
    except requests.exceptions.RequestException as e:
        assert False, f"Request to progress stream endpoint failed: {e}"

test_stream_real_time_progress_updates()