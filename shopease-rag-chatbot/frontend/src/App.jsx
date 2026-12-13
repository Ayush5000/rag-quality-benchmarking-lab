import { useEffect, useState } from 'react';
import {
  BookOpen,
  Bot,
  CreditCard,
  MessageCircle,
  Send,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  Truck,
  User,
  X,
} from 'lucide-react';

const CHATBOT_API = import.meta.env.VITE_CHATBOT_API_URL || 'http://127.0.0.1:8001';

const PRODUCTS = [
  {
    id: 1,
    name: 'AeroPulse Wireless Headphones',
    category: 'Electronics',
    price: 149,
    badge: 'COD Eligible · 1-Yr Warranty',
    question: 'What is the warranty and return policy for electronics priced at $149?',
  },
  {
    id: 2,
    name: 'UltraBook Pro 14" Laptop',
    category: 'Electronics',
    price: 899,
    badge: 'Prepaid Only (> $200) · 1-Yr Warranty',
    question: 'Can I pay via Cash on Delivery for an $899 laptop and is standard shipping free?',
  },
  {
    id: 3,
    name: 'StrideFlex Running Sneakers',
    category: 'Fashion',
    price: 78,
    badge: '10-Day Free Size Exchange',
    question: 'Within how many days can I exchange sneakers for another size and is there a fee?',
  },
  {
    id: 4,
    name: 'Braided USB-C Fast Cable',
    category: 'Electronics',
    price: 18,
    badge: '90-Day Accessory Warranty',
    question: 'How long is the warranty on charging cables and what is the shipping fee for an $18 order?',
  },
  {
    id: 5,
    name: 'ShopEase Digital Gift Card',
    category: 'Gift Cards',
    price: 50,
    badge: 'Instant Delivery · Non-Refundable',
    question: 'Are ShopEase gift cards refundable or eligible for Cash on Delivery?',
  },
  {
    id: 6,
    name: 'Nordic Ceramic Coffee Set',
    category: 'Home',
    price: 64,
    badge: 'Free Shipping · 48h Damage Claim',
    question: 'What should I do if my order arrives damaged in transit?',
  },
];

const QUICK_QUESTIONS = [
  'How many days do customers have for a refund?',
  'What is the Cash on Delivery order limit?',
  'How fast is Express shipping and what does it cost?',
  'How do ShopEase loyalty reward points work?',
  'Can I cancel an order after dispatch?',
];

export default function App() {
  const [category, setCategory] = useState('All');
  const [cart, setCart] = useState([]);
  const [chatOpen, setChatOpen] = useState(true);
  const [chatbots, setChatbots] = useState([
    {
      id: 'tfidf_cosine',
      name: 'ShopEase TF-IDF Cosine Bot',
      endpoint: '/chat',
      technique: 'Word (1,2)-gram TF-IDF + Cosine Similarity',
      requires_key: false,
    },
  ]);
  const [selectedBotId, setSelectedBotId] = useState('tfidf_cosine');
  const [apiKey, setApiKey] = useState('');
  const [sessionId] = useState(() => `store-${Math.random().toString(36).slice(2, 8)}`);
  const [kbInfo, setKbInfo] = useState({ handbook_pages: 55, indexed_chunks: 28 });
  const [apiStatus, setApiStatus] = useState('checking');
  const [messages, setMessages] = useState([
    {
      role: 'bot',
      text: 'Hi! Welcome to ShopEase Store. Ask me anything from our 55-page Store Policy Handbook, or switch the similarity algorithm above to compare how different retrieval bots rank answers.',
      ranked_chunks: [],
      sources: [],
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    fetch(`${CHATBOT_API}/chatbots`)
      .then((r) => r.json())
      .then((data) => {
        setApiStatus('online');
        if (data.chatbots?.length) setChatbots(data.chatbots);
        setKbInfo({
          handbook_pages: data.handbook_pages || 55,
          indexed_chunks: data.indexed_chunks || 28,
        });
      })
      .catch(() => setApiStatus('offline'));
  }, []);

  const activeBot = chatbots.find((b) => b.id === selectedBotId) || chatbots[0];
  const visibleProducts = category === 'All' ? PRODUCTS : PRODUCTS.filter((p) => p.category === category);
  const cartTotal = cart.reduce((sum, p) => sum + p.price, 0);

  async function askChatbot(questionText) {
    const q = questionText.trim();
    if (!q || sending) return;
    setChatOpen(true);
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setInput('');
    setSending(true);

    const headers = { 'Content-Type': 'application/json' };
    if (activeBot.requires_key && apiKey.trim()) {
      headers.Authorization = `Bearer ${apiKey.trim()}`;
    }

    const start = performance.now();
    try {
      const resp = await fetch(`${CHATBOT_API}${activeBot.endpoint}`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ query: q, session_id: sessionId, top_k: 3 }),
      });
      const data = await resp.json();
      const latency = Math.round(performance.now() - start);
      if (!resp.ok) {
        setMessages((prev) => [
          ...prev,
          { role: 'bot', text: data.detail || `Error (${resp.status})`, error: true, latency },
        ]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            role: 'bot',
            text: data.answer,
            botName: activeBot.name,
            technique: data.technique || activeBot.id,
            ranked_chunks: data.ranked_chunks || [],
            contexts: data.contexts || [],
            sources: data.sources || [],
            latency,
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: 'bot',
          text: 'Store AI API is offline. Start chatbot_server.py on port 8001.',
          error: true,
        },
      ]);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="store-shell">
      <div className="store-main">
        <header className="store-nav">
          <div className="store-brand">
            <div className="logo-box">
              <ShoppingBag size={18} />
            </div>
            <div>
              <strong>ShopEase</strong>
              <small>Online Storefront</small>
            </div>
          </div>

          <nav className="cat-nav">
            {['All', 'Electronics', 'Fashion', 'Home', 'Gift Cards'].map((c) => (
              <button
                key={c}
                type="button"
                className={category === c ? 'active' : ''}
                onClick={() => setCategory(c)}
              >
                {c}
              </button>
            ))}
          </nav>

          <div className="nav-actions">
            <span className="cart-pill">
              <ShoppingCart size={14} /> Cart ({cart.length}) · ${cartTotal}
            </span>
            <button type="button" className="chat-toggle-btn" onClick={() => setChatOpen((v) => !v)}>
              <MessageCircle size={15} /> {chatOpen ? 'Hide Support AI' : 'Ask ShopEase AI'}
            </button>
          </div>
        </header>

        <section className="hero-banner">
          <div className="hero-copy">
            <span className="hero-tag">
              <BookOpen size={12} /> Grounded in {kbInfo.handbook_pages}-Page Official Policy Handbook ({kbInfo.indexed_chunks} Chapters)
            </span>
            <h1>Shop smarter with instant policy-verified AI support</h1>
            <p>
              Free standard shipping above $50 · 7-day easy refunds · $200 COD limit · 1-year electronics warranty · 5 loyalty points per $1 spent.
            </p>
          </div>
          <div className="trust-pills">
            <div><Truck size={15} /> Free Shipping &gt;$50</div>
            <div><ShieldCheck size={15} /> 7-Day Returns</div>
            <div><CreditCard size={15} /> COD up to $200</div>
          </div>
        </section>

        <section className="catalog-section">
          <div className="section-head">
            <h2>Featured Store Catalog</h2>
            <span className="muted">Click &ldquo;Ask AI Policy&rdquo; on any product to test the RAG chatbot</span>
          </div>
          <div className="product-grid">
            {visibleProducts.map((p) => (
              <article key={p.id} className="product-card">
                <div className="product-top">
                  <span className="cat-badge">{p.category}</span>
                  <strong className="price">${p.price}</strong>
                </div>
                <h3>{p.name}</h3>
                <p className="policy-badge">{p.badge}</p>
                <div className="product-actions">
                  <button
                    type="button"
                    className="btn-outline"
                    onClick={() => setCart((prev) => [...prev, p])}
                  >
                    Add to Cart
                  </button>
                  <button
                    type="button"
                    className="btn-ask"
                    onClick={() => askChatbot(p.question)}
                  >
                    <Sparkles size={13} /> Ask AI Policy
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>

      {chatOpen && (
        <aside className="chatbot-drawer">
          <div className="drawer-head">
            <div>
              <strong>ShopEase AI Assistant</strong>
              <span className={`api-dot ${apiStatus}`}>
                {apiStatus === 'online' ? 'Connected (8001)' : 'Offline'}
              </span>
            </div>
            <button type="button" className="icon-btn" onClick={() => setChatOpen(false)} aria-label="Close chat">
              <X size={16} />
            </button>
          </div>

          <div className="bot-selector">
            <label>
              <span>Similarity Sorting Technique ({chatbots.length} bots)</span>
              <select value={selectedBotId} onChange={(e) => setSelectedBotId(e.target.value)}>
                {chatbots.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </label>
            <div className="tech-desc">{activeBot.technique}</div>
            <div className="endpoint-chip">
              RAGLAB URL: <code>{`${CHATBOT_API}${activeBot.endpoint}`}</code>
            </div>
            {activeBot.requires_key && (
              <input
                type="password"
                className="key-input"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="OpenAI API Key (optional if in .env)"
              />
            )}
          </div>

          <div className="quick-chips">
            {QUICK_QUESTIONS.map((q) => (
              <button key={q} type="button" onClick={() => askChatbot(q)}>
                {q}
              </button>
            ))}
          </div>

          <div className="chat-log">
            {messages.map((m, idx) => (
              <div key={idx} className={`chat-bubble ${m.role} ${m.error ? 'err' : ''}`}>
                <div className="bubble-icon">
                  {m.role === 'user' ? <User size={13} /> : <Bot size={13} />}
                </div>
                <div className="bubble-body">
                  {m.botName && <div className="bot-tag">{m.botName} · {m.latency} ms</div>}
                  <p>{m.text}</p>
                  {m.ranked_chunks?.length > 0 && (
                    <details className="rank-details">
                      <summary>Ranked Policy Chunks ({m.ranked_chunks.length})</summary>
                      {m.ranked_chunks.map((rc, ci) => (
                        <div key={ci} className="rank-card">
                          <div className="rank-top">
                            <strong>#{ci + 1} · {rc.chapter} (p.{rc.page})</strong>
                            <span>score: {rc.similarity_score}</span>
                          </div>
                          <div>{rc.text}</div>
                        </div>
                      ))}
                    </details>
                  )}
                </div>
              </div>
            ))}
          </div>

          <form
            className="chat-input-bar"
            onSubmit={(e) => {
              e.preventDefault();
              askChatbot(input);
            }}
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about store policy..."
              disabled={sending}
            />
            <button type="submit" disabled={sending || !input.trim()}>
              <Send size={14} />
            </button>
          </form>
        </aside>
      )}
    </div>
  );
}
