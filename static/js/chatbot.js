// Chatbot frontend JavaScript to handle UI interactions and chat flow with contextual page info

document.addEventListener('DOMContentLoaded', () => {
    // Get references to chatbot elements
    const chatbotWidget = document.getElementById('chatbot-widget');
    const chatbotToggle = document.getElementById('chatbot-toggle');
    const chatbotClose = document.getElementById('chatbot-close');
    const chatbotForm = document.getElementById('chatbot-form');
    const chatbotInput = document.getElementById('chatbot-input');
    const chatbotMessages = document.getElementById('chatbot-messages');

    // Track if chatbot is already open to prevent duplicate initial messages
    let chatbotIsOpen = false;

    // Check if all required elements exist
    if (!chatbotWidget || !chatbotToggle || !chatbotClose || !chatbotForm || !chatbotInput || !chatbotMessages) {
        console.error('Chatbot: One or more required elements are missing.');
        return;
    }

    // Function to add a message to the chat window
    // sender: 'user' or 'bot'
    // text: message content or object with buttons
    function addMessage(sender, content) {
        const messageElem = document.createElement('div');
        messageElem.classList.add('chatbot-message', sender);

        if (typeof content === 'string') {
            messageElem.textContent = content;
        } else if (content && content.buttons && Array.isArray(content.buttons)) {
            // If content has buttons, render text and buttons
            if (content.text) {
                const textElem = document.createElement('div');
                textElem.textContent = content.text;
                messageElem.appendChild(textElem);
            }
            const buttonsContainer = document.createElement('div');
            buttonsContainer.classList.add('chatbot-buttons-container');
            content.buttons.forEach(button => {
                const btn = document.createElement('button');
                btn.classList.add('chatbot-button');
                btn.textContent = button.label;
                btn.addEventListener('click', () => {
                    handleButtonClick(button.action);
                });
                buttonsContainer.appendChild(btn);
            });
            messageElem.appendChild(buttonsContainer);
        } else {
            console.warn('Chatbot: Unexpected message content format.', content);
            messageElem.textContent = '...';
        }

        chatbotMessages.appendChild(messageElem);
        chatbotMessages.scrollTop = chatbotMessages.scrollHeight; // Scroll to bottom
    }

    // Handle button click actions
    function handleButtonClick(action) {
        switch(action) {
            case 'shorten_url':
                addMessage('bot', 'Please enter the URL you want to shorten:');
                break;
            case 'generate_qr':
                addMessage('bot', 'Please enter the URL for which you want to generate a QR code:');
                break;
            case 'create_password':
                addMessage('bot', 'Please enter the password you want to create:');
                break;
            case 'view_dashboard':
                addMessage('bot', 'You can view your dashboard here:');
                addMessage('bot', {
                    buttons: [
                        { label: 'Go to Dashboard', action: 'go_dashboard' }
                    ]
                });
                break;
            case 'set_expiration':
                addMessage('bot', 'Please enter the URL for which you want to set an expiration date:');
                break;
            case 'go_dashboard':
                window.location.href = '/dashboard';
                break;
            case 'clear_chat':
                chatbotMessages.innerHTML = '';
                addMessage('bot', 'Chat cleared. How can I assist you further?');
                break;
            default:
                addMessage('bot', "Sorry, I didn't understand that. Could you please rephrase?");
        }
    }

    // Show chatbot widget on page load automatically
    function openChatbot() {
        if (chatbotIsOpen) {
            return; // Prevent duplicate open
        }
        chatbotIsOpen = true;
        chatbotWidget.style.display = 'flex';
        chatbotToggle.style.display = 'none';
        if (chatbotInput) {
            chatbotInput.focus();
        }
        // Clear previous messages to avoid duplicates
        chatbotMessages.innerHTML = '';
        // Get current page context
        const pageContext = getPageContext();
        // Show initial greeting with dashboard services buttons only on dashboard page
        if (pageContext === 'dashboard') {
            addMessage('bot', {
                text: 'Hello! I am your friendly assistant. How can I help you today? Here are some services you can use:',
                buttons: [
                    { label: 'Shorten URL', action: 'shorten_url' },
                    { label: 'Generate QR Code', action: 'generate_qr' },
                    { label: 'Create Password', action: 'create_password' },
                    { label: 'View Dashboard', action: 'view_dashboard' },
                    { label: 'Set Expiration Date', action: 'set_expiration' }
                ]
            });
        } else {
            // Show simple greeting without buttons
            addMessage('bot', 'Hello! I am your friendly assistant. How can I help you today?');
        }
    }

    // Minimize chatbot widget
    function minimizeChatbot() {
        chatbotWidget.style.display = 'none';
        chatbotToggle.style.display = 'block';
        chatbotMessages.innerHTML = ''; // Clear messages on minimize
        chatbotIsOpen = false; // Reset open flag to allow fresh open
    }

    // Open chatbot on page load after a delay of 3 seconds
    setTimeout(() => {
        // Only show chatbot on dashboard page after 3 visits or delay
        const pageContext = getPageContext();
        if (pageContext === 'dashboard') {
            // Track visits in localStorage
            let visitCount = parseInt(localStorage.getItem('dashboardVisitCount') || '0', 10);
            visitCount += 1;
            localStorage.setItem('dashboardVisitCount', visitCount.toString());
            if (visitCount >= 3) {
                openChatbot();
            }
        } else {
            // Hide chatbot on other pages
            const chatbotWidget = document.getElementById('chatbot-widget');
            const chatbotToggle = document.getElementById('chatbot-toggle');
            if (chatbotWidget) {
                chatbotWidget.style.display = 'none';
            }
            if (chatbotToggle) {
                chatbotToggle.style.display = 'none';
            }
        }
    }, 3000);

    // Show chatbot widget when toggle button clicked
    chatbotToggle.addEventListener('click', () => {
        openChatbot();
    });

    // Close chatbot widget when close button clicked
    chatbotClose.addEventListener('click', () => {
        minimizeChatbot();
    });

    // Get current page name from URL path for context
    function getPageContext() {
        const path = window.location.pathname.toLowerCase();
        if (path.includes('/register')) return 'register';
        if (path.includes('/login')) return 'login';
        if (path.includes('/dashboard')) return 'dashboard';
        if (path.includes('/activity-log')) return 'activity log';
        return '';
    }

    // Handle form submission (user sends message)
    chatbotForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const userMessage = chatbotInput.value.trim();
        if (!userMessage) return;

        // Disable input and button to prevent multiple submissions
        chatbotInput.disabled = true;
        const submitButton = chatbotForm.querySelector('button[type="submit"]');
        if (submitButton) {
            submitButton.disabled = true;
        }

        // Display user message
        addMessage('user', userMessage);
        chatbotInput.value = '';

        // Send message and page context to backend API
        const pageContext = getPageContext();

        fetch('/api/chatbot', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ message: userMessage, page: pageContext })
        })
        .then(response => response.json())
        .then(data => {
            // Display bot response with buttons if any
            if (data.action === 'signup') {
                addMessage('bot', {
                    text: data.response,
                    buttons: [
                        { label: 'Sign Up', action: 'signup' }
                    ]
                });
            } else if (data.action === 'login') {
                addMessage('bot', {
                    text: data.response,
                    buttons: [
                        { label: 'Log In', action: 'login' }
                    ]
                });
            } else {
                addMessage('bot', data.response);
            }
        })
        .catch(error => {
            addMessage('bot', "Sorry, I'm having trouble responding right now.");
            console.error('Chatbot API error:', error);
        })
        .finally(() => {
            // Re-enable input and button after response
            chatbotInput.disabled = false;
            if (submitButton) {
                submitButton.disabled = false;
            }
            chatbotInput.focus();
        });
    });
});
