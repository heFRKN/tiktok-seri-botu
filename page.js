// TikTok web'in kendi mesajlaşma nesnelerine (React içinden) ulaşır.
// Sohbet açılmadığı için okunmamış mesajlar "görüldü" olmaz.
(() => {
  const ROW = '[data-e2e="dm-new-conversation-item"]';
  const convs = new Map();
  let getUser = null;

  function* hooks(el) {
    const key = Object.keys(el).find((k) => k.startsWith('__reactFiber$'));
    for (let node = key && el[key], d = 0; node && d < 14; d++, node = node.return)
      for (let h = node.memoizedState, i = 0; h && i < 50; i++, h = h.next) yield h.memoizedState;
  }

  function collect() {
    for (const row of document.querySelectorAll(ROW)) {
      let conv = null;
      for (const state of hooks(row)) {
        const store = Array.isArray(state) ? state[0] : state;
        if (!getUser && typeof store?.getUser === 'function') getUser = store.getUser;
        if (!conv && state?.current?.instance?.coreInfo) conv = state.current;
        if (conv && getUser) break;
      }
      if (conv) convs.set(conv.id, conv);
    }
  }

  const time = (m) => (m ? new Date(m.createdAt).getTime() : 0);
  const timeout = (ms) => new Promise((_, no) => setTimeout(() => no(new Error('zaman aşımı')), ms));

  window.__streak = {
    chats() {
      collect();
      return [...convs.values()].map((c) => {
        const user = getUser?.(c.toParticipantUserId);
        return {
          id: c.id,
          username: user?.uniqueId || '',
          name: user?.nickname || '',
          last: time(c.instance.lastMessage),
          ok: c.isSingleChat && !c.isStrangerConversation && !c.instance.isBlocked
            && c.toParticipantUserId !== c.instance.__internal_ctx.option.userId,
        };
      });
    },
    scroll() {
      const rows = document.querySelectorAll(ROW);
      rows[rows.length - 1]?.scrollIntoView();
    },
    messages(id) {
      const conv = convs.get(id).instance;
      const me = String(conv.__internal_ctx.option.userId);
      return {
        more: conv.hasMoreMessages,
        list: conv.getMessageList().map((m) => {
          const scene = m.scene || '';
          const read = (field) => {
            const hit = scene.startsWith('streak')
              && JSON.stringify(m.content).match(new RegExp(`streak_badge_streak_${field}\\W+(\\d+)`));
            return hit ? Number(hit[1]) : 0;
          };
          return {
            time: time(m), mine: String(m.sender) === me, notice: m.type === 1,
            scene, num: read('num'), level: read('level'),
          };
        }),
      };
    },
    async more(id) {
      const result = await Promise.race([convs.get(id).api.loadMoreMessages(), timeout(20000)]);
      return !!result?.ok;
    },
    async send(id, text) {
      const result = await Promise.race([convs.get(id).api.sendTextMessage(text), timeout(20000)]);
      return result?.ok ? '' : String(result?.error?.message || result?.error || 'bilinmeyen hata');
    },
  };
})();
