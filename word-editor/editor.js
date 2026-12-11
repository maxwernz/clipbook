import { SuperDoc } from 'superdoc';
import 'superdoc/style.css';

const docxType = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
let activeEditor;
let generation;
let bridge;

function loadDocument(id, name, encoded) {
  generation = id;
  activeEditor?.destroy();
  activeEditor = undefined;
  const bytes = Uint8Array.from(atob(encoded), character => character.charCodeAt(0));
  const file = new File([bytes], name, { type: docxType });

  function reportError({ error, code }) {
    if (generation === id && code !== 'edit-rejected') {
      bridge.loadError(id, String(error?.message ?? error));
    }
  }

  try {
    activeEditor = new SuperDoc({
      selector: '#editor',
      toolbar: '#toolbar',
      document: file,
      documentMode: 'editing',
      telemetry: { enabled: false },
      zoom: { mode: 'fit-width', min: 25, max: 100 },
      onReady: () => bridge.documentReady(id),
      onEditorUpdate: () => bridge.documentChanged(id),
      onContentError: reportError,
      onException: reportError,
    });
  } catch (error) {
    reportError({ error });
  }
}

function toBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

async function exportDocument(id) {
  try {
    const blob = await activeEditor.export({ triggerDownload: false });
    bridge.exportFinished(id, await toBase64(blob), '');
  } catch (error) {
    bridge.exportFinished(id, '', String(error?.message ?? error));
  }
}

const channelScript = document.createElement('script');
channelScript.src = '/qtwebchannel.js';
channelScript.onload = () => {
  new window.QWebChannel(window.qt.webChannelTransport, channel => {
    bridge = channel.objects.clipbook;
    bridge.loadRequested.connect(loadDocument);
    bridge.exportRequested.connect(exportDocument);
    bridge.unloadRequested.connect(() => {
      generation = undefined;
      activeEditor?.destroy();
      activeEditor = undefined;
    });
    bridge.editorReady();
  });
};
document.head.append(channelScript);
