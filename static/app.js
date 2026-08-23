const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
let catalog = { proxies: [], groups: [], templates: [] };

function toast(message) {
  const node = $('#toast'); node.textContent = message; node.classList.add('show');
  clearTimeout(toast.timer); toast.timer = setTimeout(() => node.classList.remove('show'), 3500);
}
async function jsonFetch(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
  if (!response.ok || data.ok === false) throw new Error(data.error || 'Request failed');
  return data;
}
function options(items, valueKey, labelKey, emptyLabel = '') {
  return (emptyLabel ? `<option value="">${emptyLabel}</option>` : '') + items.map(item =>
    `<option value="${item[valueKey]}">${escapeHtml(item[labelKey] || item.host)}</option>`).join('');
}
function escapeHtml(text) {
  const node = document.createElement('div'); node.textContent = text ?? ''; return node.innerHTML;
}
function fillGroupDropdown(control) {
  $('.multi-menu', control).innerHTML = catalog.groups.map(group =>
    `<label><input type="checkbox" value="${escapeHtml(group.groupid)}"><span>${escapeHtml(group.name)}</span></label>`
  ).join('') || '<p>No groups available</p>';
  $$('input', control).forEach(input => input.addEventListener('change', () => updateGroupDropdown(control)));
  updateGroupDropdown(control);
}
function selectedGroups(control) {
  return $$('input:checked', control).map(input => input.value);
}
function updateGroupDropdown(control) {
  const selected = $$('input:checked', control);
  const placeholder = control.dataset.placeholder;
  $('.multi-trigger', control).textContent = selected.length === 0
    ? placeholder
    : selected.length === 1 ? selected[0].nextElementSibling.textContent : `${selected.length} groups selected`;
}
async function loadCatalog() {
  const status = $('#connection');
  try {
    const groupData = await jsonFetch('/api/groups');
    catalog.groups = groupData.groups;
    status.className = 'connection ok'; status.innerHTML = '<i></i> Zabbix connected';
    fillGroupDropdown($('#default-group'));
    $$('.host-row').forEach(fillSelects);

    // Proxies and templates are optional; group selection remains usable when
    // the Zabbix account cannot read those resources.
    try {
      const data = await jsonFetch('/api/catalog');
      catalog.proxies = data.proxies;
      catalog.templates = data.templates;
    } catch (error) {
      toast(`Groups loaded. Optional catalog unavailable: ${error.message}`);
    }
    $('#default-proxy').innerHTML = options(catalog.proxies, 'proxyid', 'host', 'No proxy');
    $('#default-template').innerHTML = options(catalog.templates, 'templateid', 'name', 'No template');
    $$('.host-row').forEach(fillSelects);
  } catch (error) {
    status.className = 'connection bad'; status.innerHTML = '<i></i> Connection failed';
    toast(error.message);
  }
}
function fillSelects(row) {
  fillGroupDropdown($('.multi-select[data-name=groupids]', row));
  $('[name=proxyid]', row).innerHTML = options(catalog.proxies, 'proxyid', 'host', 'No proxy');
  $('[name=templateid]', row).innerHTML = options(catalog.templates, 'templateid', 'name', 'No template');
}
function renderRows(hosts) {
  const container = $('#rows'); container.innerHTML = '';
  for (const [i, host] of hosts.entries()) {
    const row = $('#row-template').content.firstElementChild.cloneNode(true);
    $('.index', row).textContent = i + 1; fillSelects(row);
    for (const [key, value] of Object.entries(host)) { const field = $(`[name=${key}]`, row); if (field) field.value = value; }
    $('.add-host', row).addEventListener('click', () => addHost(row)); container.append(row);
  }
  $('#row-count').textContent = `${hosts.length} server${hosts.length === 1 ? '' : 's'} ready for review.`;
  $('#review').classList.remove('hidden'); $('#review').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
async function parseInput() {
  const button = $('#parse'); button.disabled = true; button.textContent = 'Reading…';
  const form = new FormData();
  if ($('#file').files[0]) form.append('file', $('#file').files[0]); else form.append('text', $('#source').value);
  try {
    const data = await jsonFetch('/api/parse', { method: 'POST', body: form });
    if (!data.hosts.length) throw new Error(data.errors[0] || 'No servers found in the input.');
    renderRows(data.hosts);
    const warning = $('#parse-errors');
    warning.textContent = data.errors.join('\n'); warning.classList.toggle('hidden', !data.errors.length);
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; button.innerHTML = 'Review servers <span>→</span>'; }
}
async function addHost(row) {
  const payload = Object.fromEntries($$('input, select, textarea', row).filter(field => field.name).map(field => [field.name, field.value.trim()]));
  const groupControl = $('.multi-select[data-name=groupids]', row);
  payload.groupids = selectedGroups(groupControl);
  if (!payload.groupids.length) { $('.multi-trigger', groupControl).focus(); toast('Choose at least one host group.'); return; }
  const button = $('.add-host', row); button.disabled = true; button.textContent = 'Adding…'; row.classList.remove('failed');
  try {
    const data = await jsonFetch('/api/hosts', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
    row.classList.add(data.status); $$('.fields input, .fields select, .fields textarea, .fields button', row).forEach(field => field.disabled = true);
    button.textContent = data.status === 'created' ? 'Added' : 'Skipped';
    $('.result', row).textContent = data.status === 'created' ? `Host ID ${data.hostid}` : data.message;
  } catch (error) {
    row.classList.add('failed'); button.disabled = false; button.textContent = 'Retry'; $('.result', row).textContent = error.message;
  }
}

$('#parse').addEventListener('click', parseInput);
$('#example').addEventListener('click', () => { $('#file').value = ''; $('#source').value = '10.20.1.15:web-production-01\n10.20.1.16:web-production-02'; });
$('#clear').addEventListener('click', () => { $('#review').classList.add('hidden'); $('#rows').innerHTML = ''; $('#source').value = ''; $('#file').value = ''; window.scrollTo({top: 0, behavior: 'smooth'}); });
$('#apply-defaults').addEventListener('click', () => {
  const groupids = selectedGroups($('#default-group'));
  const mapping = { proxyid: $('#default-proxy').value, templateid: $('#default-template').value };
  $$('.host-row:not(.success):not(.skipped)').forEach(row => {
    const control = $('.multi-select[data-name=groupids]', row);
    $$('input', control).forEach(input => { input.checked = groupids.includes(input.value); });
    updateGroupDropdown(control);
    Object.entries(mapping).forEach(([name, value]) => { $(`[name=${name}]`, row).value = value; });
  });
  toast('Defaults applied to pending rows.');
});
document.addEventListener('click', event => {
  const trigger = event.target.closest('.multi-trigger');
  if (trigger) {
    const control = trigger.closest('.multi-select');
    const opening = !control.classList.contains('open');
    $$('.multi-select.open').forEach(item => { item.classList.remove('open'); $('.multi-trigger', item).setAttribute('aria-expanded', 'false'); });
    control.classList.toggle('open', opening);
    trigger.setAttribute('aria-expanded', String(opening));
    return;
  }
  if (!event.target.closest('.multi-select')) {
    $$('.multi-select.open').forEach(item => { item.classList.remove('open'); $('.multi-trigger', item).setAttribute('aria-expanded', 'false'); });
  }
});
const dropzone = $('#dropzone');
['dragenter','dragover'].forEach(type => dropzone.addEventListener(type, event => { event.preventDefault(); dropzone.classList.add('drag'); }));
['dragleave','drop'].forEach(type => dropzone.addEventListener(type, event => { event.preventDefault(); dropzone.classList.remove('drag'); }));
dropzone.addEventListener('drop', event => { $('#file').files = event.dataTransfer.files; toast(event.dataTransfer.files[0]?.name || 'File selected'); });
$('#file').addEventListener('change', event => toast(event.target.files[0]?.name || 'File selected'));
loadCatalog();
