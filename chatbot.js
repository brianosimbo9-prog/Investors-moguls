if (!document.body.classList.contains("admin-page")) {
  const chatbot = document.createElement("div");
  chatbot.className = "chatbot";
  chatbot.innerHTML = `
    <button class="chatbot-launcher" type="button" aria-label="Open chat" aria-expanded="false" aria-controls="chatbot-panel">
      <span class="chatbot-launcher-mark" aria-hidden="true">+</span>
      <span>Ask us</span>
      <span class="chatbot-launcher-spark" aria-hidden="true"></span>
    </button>
    <section class="chatbot-panel" id="chatbot-panel" role="dialog" aria-labelledby="chatbot-title" hidden>
      <header class="chatbot-header">
        <div class="chatbot-brand">
          <span class="chatbot-avatar" aria-hidden="true">I</span>
          <div>
            <p class="chatbot-kicker">Group assistant</p>
            <h2 id="chatbot-title">The INVESTORS</h2>
          </div>
        </div>
        <div class="chatbot-header-actions">
          <button class="chatbot-clear" type="button" aria-label="Start a new chat" title="Start a new chat">↻</button>
          <button class="chatbot-close" type="button" aria-label="Close chat">×</button>
        </div>
      </header>
      <p class="chatbot-privacy">
        <span class="chatbot-privacy-mark" aria-hidden="true">i</span>
        <span>Ask about the website or type a member's first name to check contributions. Please don't share private information.</span>
      </p>
      <div class="chatbot-options">
        <p class="chatbot-options-title">Quick topics <span>Choose one</span></p>
        <div role="group" aria-label="Choose a topic" class="chatbot-option-list">
          <button class="chatbot-option chatbot-prompt" type="button" data-prompt="When is the next meeting?"><span class="chatbot-option-index" aria-hidden="true">01</span>Meeting details</button>
          <button class="chatbot-option chatbot-prompt" type="button" data-prompt="I want to check a member's contribution."><span class="chatbot-option-index" aria-hidden="true">02</span>Check a contribution</button>
          <button class="chatbot-option chatbot-prompt" type="button" data-prompt="Who are the group officials?"><span class="chatbot-option-index" aria-hidden="true">03</span>Officials</button>
          <button class="chatbot-option chatbot-prompt" type="button" data-prompt="What are the payment details?"><span class="chatbot-option-index" aria-hidden="true">04</span>Payment details</button>
          <button class="chatbot-option chatbot-prompt" type="button" data-prompt="Install the app" data-install-help="true"><span class="chatbot-option-index" aria-hidden="true">05</span>Install the app</button>
        </div>
        <a class="chatbot-option chatbot-option-admin" id="chatbot-whatsapp-link" href="/contact/" target="_blank" rel="noopener noreferrer"><span class="chatbot-whatsapp-mark" aria-hidden="true">WA</span>Chat with admin on WhatsApp<span class="chatbot-option-arrow" aria-hidden="true">↗</span></a>
      </div>
      <div class="chatbot-messages" role="log" aria-live="polite" aria-relevant="additions text"></div>
      <form class="chatbot-form">
        <label class="chatbot-label" for="chatbot-input">Your message</label>
        <div class="chatbot-composer">
          <textarea id="chatbot-input" name="message" rows="2" maxlength="1200" inputmode="text" placeholder="Ask a question or type a first name..." required></textarea>
          <button class="chatbot-send" type="submit" aria-label="Send message" disabled>
            <span>Send</span><span class="chatbot-send-icon" aria-hidden="true">↑</span>
          </button>
        </div>
        <div class="chatbot-form-footer">
          <span class="chatbot-status" role="status" aria-live="polite"></span>
          <span class="chatbot-input-hint">Enter sends · Shift+Enter for a new line</span>
        </div>
      </form>
    </section>
  `;
  document.body.append(chatbot);

  const launcher = chatbot.querySelector(".chatbot-launcher");
  const panel = chatbot.querySelector(".chatbot-panel");
  const clearButton = chatbot.querySelector(".chatbot-clear");
  const closeButton = chatbot.querySelector(".chatbot-close");
  const chatLog = chatbot.querySelector(".chatbot-messages");
  const optionList = chatbot.querySelector(".chatbot-option-list");
  const chatForm = chatbot.querySelector(".chatbot-form");
  const chatInput = chatbot.querySelector("#chatbot-input");
  const sendButton = chatbot.querySelector(".chatbot-send");
  const chatStatus = chatbot.querySelector(".chatbot-status");
  const promptButtons = chatbot.querySelectorAll(".chatbot-prompt");
  const chatHistory = [];

  function updateWhatsAppLink(data) {
    const link = chatbot.querySelector("#chatbot-whatsapp-link");
    if (data?.adminWhatsAppUrl) link.href = data.adminWhatsAppUrl;
  }

  updateWhatsAppLink(window.investorsPublicData);
  document.addEventListener("investors:public-data", (event) => {
    updateWhatsAppLink(event.detail);
  });

  function appendChatMessage(role, text) {
    const message = document.createElement(role === "assistant" ? "div" : "p");
    message.className = `chatbot-message chatbot-message-${role}`;
    if (role === "assistant") {
      const avatar = document.createElement("span");
      avatar.className = "chatbot-message-avatar";
      avatar.setAttribute("aria-hidden", "true");
      avatar.textContent = "I";
      const bubble = document.createElement("p");
      bubble.className = "chatbot-message-copy";
      bubble.textContent = text;
      message.append(avatar, bubble);
    } else {
      message.textContent = text;
    }
    chatLog.append(message);
    chatLog.scrollTop = chatLog.scrollHeight;
    return message;
  }

  function appendTypingIndicator() {
    const indicator = document.createElement("div");
    indicator.className = "chatbot-typing";
    indicator.setAttribute("aria-hidden", "true");
    indicator.innerHTML = `
      <span class="chatbot-message-avatar">I</span>
      <span class="chatbot-typing-bubble">
        <span class="chatbot-typing-dot"></span>
        <span class="chatbot-typing-dot"></span>
        <span class="chatbot-typing-dot"></span>
      </span>
    `;
    chatLog.append(indicator);
    chatLog.scrollTop = chatLog.scrollHeight;
    return indicator;
  }

  function appendRetryMessage(questionBubble, question, error) {
    const notice = document.createElement("div");
    notice.className = "chatbot-retry-message";
    notice.setAttribute("role", "alert");
    const message = document.createElement("p");
    message.textContent = `I couldn't complete that request. ${error}`;
    const retryButton = document.createElement("button");
    retryButton.type = "button";
    retryButton.className = "chatbot-retry-button";
    retryButton.textContent = "Try again";
    retryButton.addEventListener("click", () => {
      if (chatInput.disabled) return;
      questionBubble.remove();
      notice.remove();
      chatInput.value = question;
      resizeChatInput();
      updateSendButton();
      chatForm.requestSubmit();
    });
    notice.append(message, retryButton);
    chatLog.append(notice);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function updateSendButton() {
    sendButton.disabled = chatInput.disabled || !chatInput.value.trim();
  }

  function setChatBusy(isBusy) {
    chatInput.disabled = isBusy;
    clearButton.disabled = isBusy;
    promptButtons.forEach((button) => {
      button.disabled = isBusy;
    });
    updateSendButton();
    if (isBusy) {
      chatForm.setAttribute("aria-busy", "true");
    } else {
      chatForm.removeAttribute("aria-busy");
    }
  }

  const welcomeMessage =
    "Welcome! Ask about the website or type a member's first name to check contributions.";
  const installInstructions = `📱 Install Investors Moguls on your phone

Android (Chrome):
1. Open investors-moguls.vercel.app in Chrome
2. Tap "Install app" if it appears, or tap the 3 dots ⋮ at top right
3. Tap "Install app" or "Add to Home screen"
4. Tap Install. The Moguls icon will appear on your phone like a normal app.

iPhone (Safari):
1. Open investors-moguls.vercel.app in Safari
2. Tap the Share button ⬆️ at the bottom
3. Scroll and tap "Add to Home Screen"
4. Tap Add.

Note: This is not from Play Store, it installs directly from our official link. It is safe, small, and updates automatically. You will still log in with your normal details. If install does not appear, update Chrome, open the link again, and wait a few seconds.`;
  const installIntentTerms = [
    "install",
    "installation",
    "download",
    "apk",
    "add to home",
    "home screen",
    "procedure",
    "how to get the app",
    "get app",
    "phone app",
    "app",
  ];

  function normalizeInstallIntent(message) {
    return message
      .toLocaleLowerCase()
      .trim()
      .replace(/[^\p{L}\p{N}\s]/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function addToChatHistory(role, content) {
    chatHistory.push({ role, content });
    if (chatHistory.length > 10) chatHistory.splice(0, chatHistory.length - 10);
  }

  function appendInstallFollowupActions() {
    const actions = document.createElement("div");
    actions.className = "chatbot-install-actions";
    actions.setAttribute("role", "group");
    actions.setAttribute("aria-label", "Installation feedback");

    [
      [
        "I have installed it",
        "Karibu sana! 🎉 Open the Moguls icon anytime to check meetings and savings. Need help with anything else?",
      ],
      [
        "It is not working",
        "Sorry about that. Tell me: are you on Android or iPhone, and what do you see on your screen? You can also continue using the website normally, everything works the same.",
      ],
    ].forEach(([label, reply]) => {
      const button = document.createElement("button");
      button.className = "chatbot-install-action";
      button.type = "button";
      button.textContent = label;
      button.addEventListener("click", () => {
        actions.remove();
        addToChatHistory("user", label);
        addToChatHistory("assistant", reply);
        appendChatMessage("assistant", reply);
        chatInput.focus();
      });
      actions.append(button);
    });

    chatLog.append(actions);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function showInstallInstructions(message) {
    chatInput.value = "";
    resizeChatInput();
    updateSendButton();
    addToChatHistory("user", message);
    appendChatMessage("user", message);
    addToChatHistory("assistant", installInstructions);
    appendChatMessage("assistant", installInstructions);
    appendInstallFollowupActions();
  }

  function resizeChatInput() {
    chatInput.style.height = "auto";
    const height = Math.min(chatInput.scrollHeight, 120);
    chatInput.style.height = `${height}px`;
    chatInput.style.overflowY = chatInput.scrollHeight > 120 ? "auto" : "hidden";
  }

  appendChatMessage("assistant", welcomeMessage);

  promptButtons.forEach((button) => {
    button.addEventListener("click", () => {
      if (chatInput.disabled) return;
      if (button.dataset.installHelp === "true") {
        showInstallInstructions(button.dataset.prompt);
        return;
      }
      chatInput.value = button.dataset.prompt;
      updateSendButton();
      chatForm.requestSubmit();
    });
  });

  function openChat() {
    panel.hidden = false;
    document.body.classList.add("chatbot-open");
    launcher.setAttribute("aria-expanded", "true");
    launcher.hidden = true;
    chatInput.focus({ preventScroll: true });
  }

  function closeChat() {
    panel.hidden = true;
    document.body.classList.remove("chatbot-open");
    launcher.hidden = false;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }

  launcher.addEventListener("click", openChat);
  closeButton.addEventListener("click", closeChat);
  clearButton.addEventListener("click", () => {
    if (chatInput.disabled) return;
    chatHistory.length = 0;
    chatLog.replaceChildren();
    chatStatus.textContent = "";
    chatInput.value = "";
    optionList.scrollLeft = 0;
    resizeChatInput();
    updateSendButton();
    appendChatMessage("assistant", welcomeMessage);
    chatInput.focus();
  });
  panel.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeChat();
  });
  chatInput.addEventListener("input", () => {
    resizeChatInput();
    updateSendButton();
  });
  chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      chatForm.requestSubmit();
    }
  });

  chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = chatInput.value.trim();
    if (!message) return;

    const normalizedMessage = normalizeInstallIntent(message);
    if (installIntentTerms.some((term) => normalizedMessage.includes(term))) {
      showInstallInstructions(message);
      return;
    }

    addToChatHistory("user", message);
    const questionBubble = appendChatMessage("user", message);
    chatInput.value = "";
    resizeChatInput();
    setChatBusy(true);
    const typingIndicator = appendTypingIndicator();
    chatStatus.textContent = "The assistant is thinking...";

    try {
      const csrfResponse = window.investorsPublicData?.csrfToken
        ? {
            ok: true,
            json: async () => ({
              csrfToken: window.investorsPublicData.csrfToken,
            }),
          }
        : await fetch("/api/csrf");
      if (!csrfResponse.ok) {
        throw new Error("Unable to start a chat. Please refresh the page.");
      }
      const { csrfToken } = await csrfResponse.json();
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ messages: chatHistory.slice(-8) }),
      });
      const contentType = response.headers.get("content-type") || "";
      if (!contentType.includes("application/json")) {
        throw new Error(
          "The chat service returned an unexpected response. Please refresh and try again.",
        );
      }
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.error || "The assistant is unavailable.");
      }

      typingIndicator.remove();
      chatHistory.push({ role: "assistant", content: result.reply });
      if (chatHistory.length > 10) chatHistory.splice(0, chatHistory.length - 10);
      appendChatMessage("assistant", result.reply);
      chatStatus.textContent = "";
    } catch (error) {
      typingIndicator.remove();
      const latestMessage = chatHistory[chatHistory.length - 1];
      if (latestMessage?.role === "user" && latestMessage.content === message) {
        chatHistory.pop();
      }
      chatStatus.textContent = "";
      appendRetryMessage(
        questionBubble,
        message,
        error instanceof Error ? error.message : "Please try again.",
      );
    } finally {
      setChatBusy(false);
      if (!panel.hidden) chatInput.focus();
    }
  });
}
