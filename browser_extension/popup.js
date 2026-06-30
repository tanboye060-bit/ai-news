// AI情报采集助手 - Chrome Extension Popup Logic

const DEFAULT_SERVER = 'http://localhost:8000';
const DEFAULT_TOKEN = 'ai-news-webhook-token-change-me';

// 初始化：获取当前页面信息
chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  if (tabs[0]) {
    document.getElementById('title').value = tabs[0].title || '';
    document.getElementById('url').value = tabs[0].url || '';
  }
});

// 加载已保存的配置
chrome.storage.local.get(['serverUrl', 'token'], (data) => {
  document.getElementById('serverUrl').value = data.serverUrl || DEFAULT_SERVER;
  document.getElementById('token').value = data.token || DEFAULT_TOKEN;
});

// 保存配置
document.getElementById('configBtn').addEventListener('click', () => {
  const serverUrl = document.getElementById('serverUrl').value.trim();
  const token = document.getElementById('token').value.trim();
  chrome.storage.local.set({ serverUrl, token }, () => {
    showStatus('配置已保存', 'success');
  });
});

// 保存文章
document.getElementById('saveBtn').addEventListener('click', async () => {
  const title = document.getElementById('title').value.trim();
  const url = document.getElementById('url').value.trim();
  const note = document.getElementById('note').value.trim();
  const tags = document.getElementById('tags').value
    .split(',')
    .map(t => t.trim())
    .filter(t => t.length > 0);

  if (!title || !url) {
    showStatus('标题和URL不能为空', 'error');
    return;
  }

  // 获取配置
  const config = await chrome.storage.local.get(['serverUrl', 'token']);
  const serverUrl = config.serverUrl || DEFAULT_SERVER;
  const token = config.token || DEFAULT_TOKEN;

  showStatus('正在保存...', 'loading');
  document.getElementById('saveBtn').disabled = true;

  try {
    const response = await fetch(`${serverUrl}/webhooks/save-article`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Webhook-Token': token,
      },
      body: JSON.stringify({ title, url, note, tags }),
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    }

    const data = await response.json();
    if (data.ok) {
      showStatus(`保存成功！文章ID: ${data.article_id}`, 'success');
      // 清空备注
      document.getElementById('note').value = '';
      document.getElementById('tags').value = '';
    } else {
      showStatus(data.message || '保存失败', 'error');
    }
  } catch (err) {
    showStatus(`保存失败: ${err.message}\n请检查服务器地址和网络连接`, 'error');
  } finally {
    document.getElementById('saveBtn').disabled = false;
  }
});

function showStatus(msg, type) {
  const el = document.getElementById('status');
  el.textContent = msg;
  el.className = `status ${type}`;
}
