# Simple Web Chat Interface

A minimal single-page application demonstrating how to integrate with the RAG Factory Template API.

## Features

- Clean, modern chat interface
- API key authentication
- Real-time messaging
- Source attribution display
- Conversation history
- Local storage for configuration

## Setup

1. **Start the RAG Factory backend**:
   ```bash
   cd ../../backend
   docker-compose up -d
   ```

2. **Create a project and API key**:
   ```bash
   # Create project
   curl -X POST http://localhost:8000/api/v1/projects \
     -H "Content-Type: application/json" \
     -d '{"name": "Web Chat Demo", "description": "Demo project for web chat"}'
   
   # Note the project ID from the response, then create an API key
   curl -X POST http://localhost:8000/api/v1/projects/1/api-keys \
     -H "Content-Type: application/json" \
     -d '{"name": "Web Chat Key"}'
   ```

3. **Upload some documents**:
   ```bash
   curl -X POST http://localhost:8000/api/v1/projects/1/documents/upload \
     -H "X-API-Key: your-api-key" \
     -F "file=@sample.pdf"
   ```

4. **Open the chat interface**:
   - Simply open `index.html` in your web browser
   - Or serve it with a local server:
     ```bash
     python -m http.server 8080
     # Then open http://localhost:8080
     ```

5. **Configure the interface**:
   - Enter your API key (starts with `rag_`)
   - Enter your project ID
   - Optionally change the API base URL if not using localhost

6. **Start chatting**:
   - Type your question in the input box
   - Press Enter or click Send
   - The assistant will respond based on your documents

## How It Works

The application makes HTTP POST requests to the `/api/v1/projects/{project_id}/chat` endpoint:

```javascript
fetch(`${apiBaseUrl}/api/v1/projects/${projectId}/chat`, {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
        'X-API-Key': apiKey
    },
    body: JSON.stringify({
        message: message,
        conversation_id: conversationId,
        stream: false
    })
})
```

## Customization

### Styling

Edit the `<style>` section in `index.html` to customize:
- Colors and gradients
- Font sizes and families
- Layout and spacing
- Animations

### Features

Add more features by modifying the JavaScript:
- **Streaming responses**: Set `stream: true` and handle SSE
- **File upload**: Add file input and upload documents
- **Settings panel**: Add controls for temperature, top_k, etc.
- **Message formatting**: Add markdown rendering
- **Voice input**: Integrate Web Speech API

### Example: Enable Streaming

```javascript
// Change the fetch to handle Server-Sent Events
const eventSource = new EventSource(
    `${apiBaseUrl}/api/v1/projects/${projectId}/chat?` +
    new URLSearchParams({
        message: message,
        conversation_id: conversationId,
        stream: true
    }),
    {
        headers: {
            'X-API-Key': apiKey
        }
    }
);

eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data);
    // Update message content incrementally
    updateStreamingMessage(data.token);
};
```

## Troubleshooting

### CORS Errors

If you see CORS errors in the browser console:

1. Check that the backend CORS settings allow your origin:
   ```bash
   # In backend/.env
   BACKEND_CORS_ORIGINS=http://localhost:8080,http://localhost:3000
   ```

2. Restart the backend after changing CORS settings

### Authentication Errors

- Verify your API key is correct (starts with `rag_`)
- Check that the project ID matches your API key's project
- Ensure the API key hasn't expired

### No Response

- Check that documents have been uploaded and processed
- Verify the backend is running: http://localhost:8000/docs
- Check browser console for error messages

## Production Deployment

For production use:

1. **Use HTTPS**: Always use HTTPS in production
2. **Secure API keys**: Don't hardcode keys, use environment variables
3. **Add authentication**: Implement user authentication
4. **Rate limiting**: Respect rate limits (60 req/min default)
5. **Error handling**: Add comprehensive error handling
6. **Loading states**: Show proper loading indicators
7. **Accessibility**: Add ARIA labels and keyboard navigation

## Next Steps

- Add markdown rendering for formatted responses
- Implement streaming for real-time responses
- Add document upload functionality
- Create user authentication
- Add conversation management (list, delete, export)
- Implement voice input/output
- Add mobile-responsive design improvements

## License

MIT License - feel free to use and modify for your projects.
