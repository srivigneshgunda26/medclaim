// MediClaim AI Frontend JavaScript

document.addEventListener('DOMContentLoaded', function() {
    
    // Auto-fade alerts
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(alert => {
        setTimeout(() => {
            alert.classList.add('fade');
            setTimeout(() => alert.remove(), 150);
        }, 4000);
    });

    // --- UPLOAD MODULE ---
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('fileInput');
    const uploadForm = document.getElementById('uploadForm');
    const loaderOverlay = document.getElementById('loaderOverlay');

    if (dropzone && fileInput && uploadForm) {
        // Click to select
        dropzone.addEventListener('click', () => fileInput.click());

        // Drag events
        ['dragenter', 'dragover'].forEach(eventName => {
            dropzone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                dropzone.classList.add('dragover');
            }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
            dropzone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                dropzone.classList.remove('dragover');
            }, false);
        });

        function validateFile(file) {
            const allowedExtensions = ['pdf', 'png', 'jpg', 'jpeg'];
            const ext = file.name.split('.').pop().toLowerCase();
            if (!allowedExtensions.includes(ext)) {
                alert("Invalid file type. Only PDF, PNG, JPG, and JPEG files are allowed.");
                return false;
            }
            if (file.size > 10 * 1024 * 1024) {
                alert("File size exceeds the 10MB limit.");
                return false;
            }
            return true;
        }

        // Handle drop
        dropzone.addEventListener('drop', (e) => {
            const dt = e.dataTransfer;
            const files = dt.files;
            if (files.length > 0) {
                if (validateFile(files[0])) {
                    fileInput.files = files;
                    handleUpload();
                }
            }
        });

        // Handle file input select
        fileInput.addEventListener('change', () => {
            if (fileInput.files.length > 0) {
                if (validateFile(fileInput.files[0])) {
                    handleUpload();
                } else {
                    fileInput.value = '';
                }
            }
        });
        
        function handleUpload() {
            // Show loader overlay
            if (loaderOverlay) {
                loaderOverlay.classList.add('active');
            }
            // Auto submit
            uploadForm.submit();
        }
    }

    // --- CLAIM CHATBOT INTERACTION ---
    const chatForm = document.getElementById('chatForm');
    const chatInput = document.getElementById('chatInput');
    const chatMessages = document.getElementById('chatMessages');
    const clearChatBtn = document.getElementById('clearChatBtn');
    const claimIdEl = document.getElementById('activeClaimId');

    if (chatForm && chatInput && chatMessages) {
        // Scroll to bottom initially
        chatMessages.scrollTop = chatMessages.scrollHeight;

        chatForm.addEventListener('submit', function(e) {
            e.preventDefault();
            const message = chatInput.value.trim();
            if (!message) return;

            // Clear input
            chatInput.value = '';

            // Add user message to UI
            appendMessage('user', message);

            // Add typing indicator
            const typingId = appendTypingIndicator();

            const claimId = claimIdEl ? claimIdEl.value : null;

            // Call Flask Chat API
            fetch('/api/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    claim_id: claimId,
                    message: message
                })
            })
            .then(res => res.json())
            .then(data => {
                // Remove typing indicator
                removeElement(typingId);
                
                if (data.response) {
                    appendMessage('model', data.response);
                } else if (data.error) {
                    appendMessage('model', `Error: ${data.error}`);
                }
            })
            .catch(err => {
                removeElement(typingId);
                appendMessage('model', 'Error connecting to Gemini API. Please check your key or try again.');
                console.error(err);
            });
        });
        
        if (clearChatBtn) {
            clearChatBtn.addEventListener('click', function() {
                const claimId = claimIdEl ? claimIdEl.value : 'general';
                fetch(`/api/chat/clear/${claimId}`, { method: 'POST' })
                .then(res => res.json())
                .then(data => {
                    if (data.success) {
                        chatMessages.innerHTML = `
                            <div class="chat-bubble model">
                                Hello! I'm MediClaim AI assistant. Ask me anything about this medical claim, suspicious billing patterns, standard treatment cost comparisons, or key fraud concerns.
                            </div>
                        `;
                    }
                });
            });
        }

        function appendMessage(role, text) {
            const bubble = document.createElement('div');
            bubble.classList.add('chat-bubble', role);
            
            // Basic markdown-like replacement for line breaks and lists
            let formattedText = text
                .replace(/\n/g, '<br>')
                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                .replace(/\* (.*?)(?:<br>|$)/g, '<li>$1</li>');
                
            if (formattedText.includes('<li>')) {
                formattedText = `<ul>${formattedText}</ul>`;
            }

            bubble.innerHTML = formattedText;
            chatMessages.appendChild(bubble);
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }

        function appendTypingIndicator() {
            const uniqueId = 'typing_' + Date.now();
            const bubble = document.createElement('div');
            bubble.id = uniqueId;
            bubble.classList.add('chat-bubble', 'model');
            bubble.innerHTML = `
                <div class="d-flex align-items-center gap-1">
                    <span class="spinner-grow spinner-grow-sm text-primary" role="status" aria-hidden="true" style="animation-duration: 0.75s;"></span>
                    <span class="spinner-grow spinner-grow-sm text-primary" role="status" aria-hidden="true" style="animation-duration: 0.75s; animation-delay: 0.15s;"></span>
                    <span class="spinner-grow spinner-grow-sm text-primary" role="status" aria-hidden="true" style="animation-duration: 0.75s; animation-delay: 0.3s;"></span>
                </div>
            `;
            chatMessages.appendChild(bubble);
            chatMessages.scrollTop = chatMessages.scrollHeight;
            return uniqueId;
        }

        function removeElement(id) {
            const el = document.getElementById(id);
            if (el) el.remove();
        }
    }
});
