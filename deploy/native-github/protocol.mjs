export const identities = ['writer', 'reviewer'];
export const repositoryPattern = /^(?!\.{1,2}\/)[a-z0-9_.-]+\/(?!\.{1,2}$)[a-z0-9_.-]+$/i;
export const tokenPattern = /^[!-~]{1,4096}$/;
export const failure = code => Object.assign(new Error(code), { code });

export function readMessage(socket) {
  return new Promise((resolve, reject) => {
    let data = '';
    const timeout = setTimeout(() => finish(failure('NATIVE_GITHUB_TIMEOUT')), 45_000);
    function finish(error, message) {
      clearTimeout(timeout);
      socket.off('close', closed);
      socket.off('end', closed);
      socket.off('data', read);
      if (error) reject(error);
      else resolve(message);
    }
    function closed() { finish(failure('NATIVE_GITHUB_DISCONNECTED')); }
    function read(chunk) {
      data += chunk;
      if (data.length > 8192) return finish(failure('NATIVE_GITHUB_MESSAGE_INVALID'));
      if (!data.includes('\n')) return;
      let message;
      try { message = JSON.parse(data); }
      catch { return finish(failure('NATIVE_GITHUB_MESSAGE_INVALID')); }
      finish(null, message);
    }
    socket.on('close', closed);
    socket.on('end', closed);
    socket.on('data', read);
    if (socket.destroyed || socket.readableEnded) closed();
  });
}

export function sendMessage(socket, message) {
  socket.write(JSON.stringify(message) + '\n');
}
