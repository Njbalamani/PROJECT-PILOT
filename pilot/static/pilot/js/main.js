(() => {
  const token = document.querySelector('meta[name="csrf-token"]')?.content || '';

  const getCookie = (name) => {
    const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
    return match ? decodeURIComponent(match[2]) : '';
  };

  const api = async (path, options = {}) => {
    const response = await fetch(path, {
      credentials: 'same-origin',
      ...options,
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCookie('csrftoken') || token,
        ...(options.headers || {}),
      },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || Object.values(data).flat().join(' ') || 'Request failed');
    return data;
  };

  const toast = (title, body = '') => {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const node = document.createElement('div');
    node.className = 'toast';
    const strong = document.createElement('strong');
    strong.textContent = title;
    const span = document.createElement('span');
    span.textContent = body;
    node.append(strong, span);
    stack.appendChild(node);
    setTimeout(() => node.remove(), 5200);
  };

  const updateUnread = (count) => {
    document.querySelectorAll('.nav-count, .icon-button .dot').forEach((node) => {
      if (count > 0) {
        node.textContent = count;
        node.hidden = false;
      } else {
        node.hidden = true;
      }
    });
  };

  const socketUrl = (path) => {
    const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${scheme}//${window.location.host}${path}`;
  };

  const connect = (path, handlers = {}) => {
    if (!window.WebSocket) return null;
    const socket = new WebSocket(socketUrl(path));
    socket.addEventListener('message', (event) => {
      let message;
      try { message = JSON.parse(event.data); } catch (_) { return; }
      if (message.type === 'notification.new') {
        toast(message.payload.title, message.payload.body);
        updateUnread(message.payload.unread_count);
      }
      if (message.type === 'activity.update') {
        document.dispatchEvent(new CustomEvent('pp:activity', { detail: message.payload }));
      }
      if (handlers[message.type]) handlers[message.type](message.payload);
    });
    socket.addEventListener('close', (event) => {
      if (event.code !== 4401 && event.code !== 4403) {
        setTimeout(() => connect(path, handlers), 5000);
      }
    });
    return socket;
  };

  const toggleSidebar = () => document.getElementById('sidebar')?.classList.toggle('open');

  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('mobile-toggle')?.addEventListener('click', toggleSidebar);
    connect('/ws/notifications/');
    const orgId = document.body.dataset.organizationId;
    if (orgId) connect(`/ws/organizations/${orgId}/`);

    if (window.gsap) {
      window.gsap.from('[data-animate]', {
        y: 18, opacity: 0, duration: 0.65, stagger: 0.07, ease: 'power3.out',
      });
      if (window.ScrollTrigger) {
        window.gsap.registerPlugin(window.ScrollTrigger);
        window.gsap.utils.toArray('.timeline-item').forEach((item) => {
          window.gsap.to(item, {
            opacity: 1, y: 0, duration: 0.5,
            scrollTrigger: { trigger: item, start: 'top 92%' },
          });
        });
      }
    } else {
      document.querySelectorAll('.timeline-item').forEach((node) => {
        node.style.opacity = 1; node.style.transform = 'none';
      });
    }
  });

  window.ProjectPilot = { api, toast, connect, updateUnread };
})();
