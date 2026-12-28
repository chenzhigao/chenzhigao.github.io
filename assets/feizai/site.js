'use strict';
document.documentElement.classList.add('js');
const $ = selector => document.querySelector(selector);
const menu = $('#primary');
function showNav(open) {
  $('.hamburger').setAttribute('aria-expanded', String(open));
  menu.classList.toggle('open', open);
}
$('.hamburger').addEventListener('click', () => showNav(!menu.classList.contains('open')));
document.addEventListener('click', event => {
  if (!event.target.closest('.hamburger')) showNav(false);
});

const search = $('#search-box');
const input = $('#query');
const results = $('#matches');
const index = [
  ['办公自动化实战', '/office/', '工作 Excel PDF PPT 文件 AI Python'],
  ['试一试 PDF 文件排序', '/office/#pdf-order', 'Python 提示词 AI 合并'],
  ['关于程序员肥仔', '/about/', '关于我 个人介绍 作品'],
  ['程序员肥仔蜕变日记', '/wechat/', '微信公众号'],
  ['程序员肥仔的视频号', '/video-channel/', '微信'],
];
let started = false, state = '';
const normalize = s => s.normalize('NFKC').toLowerCase().replace(/\s+/g, '');
function renderResults() {
  const terms = input.value.toLowerCase().trim().split(/\s+/).map(normalize);
  const found = index.filter(([name,,tags]) => terms.every(w => normalize(name + tags).includes(w)));
  const summary = document.createElement('p');
  const total = found.length;
  summary.textContent = !terms[0] ? '常用入口' : !total ? '没有匹配的文章，试试更短的关键词。' :
    '找到 ' + total + ' 条结果' + (total > 50 ? '，显示前 50 条' : '');
  if (state) summary.textContent += '　' + state;
  results.replaceChildren(summary);
  for (const [name,url] of found.slice(0, terms[0] ? 50 : 5)) {
    const link = document.createElement('a');
    link.textContent = name;
    link.href = url;
    link.addEventListener('click', () => search.close());
    results.append(link);
  }
  results.scrollTop = 0;
}
async function openSearch() {
  showNav(false);
  if (!search.open) search.showModal();
  input.focus();
  input.select();
  if (started) return renderResults();
  started = true;
  state = '正在读取文章索引…';
  renderResults();
  try {
    const res = await fetch('/content.json');
    if (!res.ok) throw Error();
    for (const item of await res.json()) {
      if (!item.title || !/^20\d\d\//.test(item.path)) continue;
      index.push([item.title, '/' + item.path, (item.tags || []).map(t => t.name).join(' ')]);
    }
    state = '';
  } catch {
    state = '文章索引加载失败，可使用文章归档。';
    started = false;
  }
  renderResults();
}
$('.search-trigger').addEventListener('click', openSearch);
$('#close-search').addEventListener('click', () => search.close());
input.addEventListener('input', renderResults);
input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.isComposing) results.querySelector('a')?.click();
});
search.addEventListener('click', e => {
  if (e.target !== search) return;
  const r = search.getBoundingClientRect();
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) search.close();
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    showNav(false);
    if (search.open) {
      e.preventDefault();
      search.close();
    }
  }
  if (e.key === '/' && !e.ctrlKey && !e.altKey && !e.metaKey && !e.target.closest('input,textarea,[contenteditable]')) {
    e.preventDefault();
    openSearch();
  }
});

if ($('#tutorials')) {
  const links = [...document.querySelectorAll('.filters a')];
  const sections = [...document.querySelectorAll('.topic-block')];
  function applyFilter(scroll) {
    const hash = location.hash;
    const group = sections.find(s => '#' + s.id === hash);
    for (const section of sections) section.hidden = !!group && section !== group;
    for (const link of links) {
      if (link.hash === (group ? hash : '#all')) link.setAttribute('aria-current','true');
      else link.removeAttribute('aria-current');
    }
    if (scroll && (group || hash === '#all')) {
      const y = $('#all').getBoundingClientRect().top + window.scrollY;
      window.scrollTo({top: Math.max(0, y - 85), behavior:'instant'});
    }
    if (hash === '#pdf-order') $('#pdf-order').scrollIntoView({behavior:'instant'});
  }
  // Keep deep links, browser history and visible category in sync.
  for (const link of links) link.addEventListener('click', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    e.preventDefault();
    if (location.hash !== link.hash) history.pushState(null, '', link.hash);
    applyFilter(false);
    if ($('#all').getBoundingClientRect().top < 0) applyFilter(true);
  });
  window.addEventListener('popstate', () => applyFilter(true));
  window.addEventListener('hashchange', () => applyFilter(true));
  applyFilter(false);
  if (location.hash) window.addEventListener('load', () => applyFilter(true), {once:true});
  const files = $('#filenames');
  function preview() {
    const names = files.value.trim().split(/[、,，\s;；]+/).filter(Boolean);
    const out = $('#num');
    $('#lex').textContent = [...names].sort().join(' → ') || '—';
    out.classList.add('error');
    if (!names.length) { out.textContent = '请输入 PDF 文件名'; return; }
    const unique = new Map();
    for (const name of names) {
      if (!/^\d+\.pdf$/i.test(name)) { out.textContent = '请确认文件编号：' + name; return; }
      const number = BigInt(name.slice(0,-4));
      if (unique.has(number)) {
        out.textContent = '编号重复：' + unique.get(number) + ' 和 ' + name + '，请先确认顺序。';
        return;
      }
      unique.set(number, name);
    }
    out.classList.remove('error');
    out.textContent = [...unique.keys()].sort((a,b) => a < b ? -1 : a > b ? 1 : 0)
      .map(n => unique.get(n)).join(' → ');
  }
  files.addEventListener('input', preview);
  for (const b of document.querySelectorAll('[data-sample]')) b.addEventListener('click', () => {
    files.value = b.dataset.sample;
    preview();
  });
  let timer;
  for (const b of document.querySelectorAll('[data-copy]')) b.addEventListener('click', async () => {
    const from = document.getElementById(b.dataset.copy);
    const status = $('.copied');
    try {
      await navigator.clipboard.writeText(from.textContent);
      status.textContent = b.dataset.copy === 'prompt' ? '提示词已复制' : 'Python 代码已复制';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(from);
      const select = window.getSelection();
      select.removeAllRanges();
      select.addRange(range);
      status.textContent = '已选中文字，请使用系统复制功能。';
    }
    clearTimeout(timer);
    timer = setTimeout(() => { status.textContent = ''; },3500);
  });
}
