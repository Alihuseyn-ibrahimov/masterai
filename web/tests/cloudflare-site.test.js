// Cloudflare-dəki statik sayt Worker-i (cloudflare/site/worker.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { indexPath } from '../../cloudflare/site/worker.js';

test('qovluq ünvanı index.html-ə çevrilir, fayl ünvanı toxunulmur', () => {
  assert.equal(indexPath('/'), '/index.html');
  assert.equal(indexPath('/docs/'), '/docs/index.html');
  assert.equal(indexPath('/dersim.html'), null);
  assert.equal(indexPath('/dersim'), null);
});

function fakeAssets(files) {
  return {
    async fetch(request) {
      const path = new URL(request.url).pathname;
      return files[path]
        ? new Response(files[path], { status: 200 })
        : new Response('', { status: 404 });
    },
  };
}

test('kök ünvan açılış səhifəsini verir', async () => {
  const env = { ASSETS: fakeAssets({ '/index.html': 'açılış' }) };
  const res = await worker.fetch(new Request('https://masterai.prdostu.com/?ref=x'), env);
  assert.equal(res.status, 200);
  assert.equal(await res.text(), 'açılış');
});

test('olmayan ünvan 404 verir, başqa səhifəyə yönləndirmir', async () => {
  const env = { ASSETS: fakeAssets({ '/index.html': 'açılış' }) };
  const res = await worker.fetch(new Request('https://masterai.prdostu.com/yoxdur'), env);
  assert.equal(res.status, 404);
  const dir = await worker.fetch(new Request('https://masterai.prdostu.com/docs/'), env);
  assert.equal(dir.status, 404);
});
