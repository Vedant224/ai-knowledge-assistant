import * as DocumentPicker from 'expo-document-picker';
import { useEffect, useRef, useState } from 'react';
import {
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

type ToolResultPayload = {
  tool: string;
  result: Record<string, unknown>;
};

type ChatApiResponse = {
  answer: string;
  route: string;
  sources?: string[];
  tool_result?: ToolResultPayload | null;
};

type Message = {
  id: string;
  role: 'user' | 'assistant' | 'error';
  text: string;
  route?: string;
  sources?: string[];
  toolResult?: ToolResultPayload | null;
};

const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? '')
  .trim()
  .replace(/\/+$/, '');

function getApiConfigError(): string | null {
  if (!API_URL || API_URL.includes('<LAPTOP_WIFI_IP>')) {
    return (
      'EXPO_PUBLIC_API_URL is not configured. Set it in mobile/.env ' +
      '(or eas.json) to http://<your-laptop-ip>:8000 and restart Expo.'
    );
  }
  return null;
}

function resolveMimeType(asset: DocumentPicker.DocumentPickerAsset): string {
  if (asset.mimeType && asset.mimeType.trim()) {
    return asset.mimeType;
  }
  const lowerName = asset.name.toLowerCase();
  if (lowerName.endsWith('.pdf')) {
    return 'application/pdf';
  }
  if (lowerName.endsWith('.txt')) {
    return 'text/plain';
  }
  return 'application/octet-stream';
}

function resolveUploadFilename(asset: DocumentPicker.DocumentPickerAsset): string {
  const base = (asset.name || 'document').split(/[/\\]/).pop()?.trim() || 'document';
  const lower = base.toLowerCase();
  if (lower.endsWith('.pdf') || lower.endsWith('.txt')) {
    return base;
  }
  const mime = resolveMimeType(asset);
  if (mime === 'application/pdf') {
    return `${base}.pdf`;
  }
  if (mime === 'text/plain') {
    return `${base}.txt`;
  }
  return base;
}

function parseErrorDetailFromText(
  rawText: string,
  fallbackStatus: number,
): string {
  if (rawText) {
    try {
      const body = JSON.parse(rawText) as { detail?: unknown };
      if (typeof body.detail === 'string' && body.detail.trim()) {
        return body.detail;
      }
    } catch {
      // Non-JSON error body; fall back to status code.
    }
  }
  return `Request failed with status ${fallbackStatus}.`;
}

async function extractErrorDetail(response: Response): Promise<string> {
  try {
    return parseErrorDetailFromText(await response.text(), response.status);
  } catch {
    return `Request failed with status ${response.status}.`;
  }
}

function uploadDocumentWithXhr(
  url: string,
  file: { uri: string; name: string; type: string },
): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append('file', file as unknown as Blob);

    // Expo SDK 58's expo/fetch rejects RN { uri, name, type } FormData parts, while
    // runtime.native.ts keeps RN's FormData + XMLHttpRequest intact for native uploads.
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url);
    // Do not manually set Content-Type; RN XHR generates the multipart boundary.
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        if (!xhr.responseText) {
          resolve(null);
          return;
        }
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          reject(new Error('Invalid JSON response from upload endpoint.'));
        }
        return;
      }
      reject(new Error(parseErrorDetailFromText(xhr.responseText, xhr.status)));
    };
    xhr.onerror = () => {
      reject(new Error('Network error while uploading document.'));
    };
    xhr.ontimeout = () => {
      reject(new Error('Document upload timed out.'));
    };
    xhr.send(form);
  });
}

function formatToolResult(toolResult: ToolResultPayload): string {
  return JSON.stringify(toolResult.result);
}

function AssistantScreen() {
  const [documents, setDocuments] = useState<string[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [uploading, setUploading] = useState(false);
  const [sending, setSending] = useState(false);

  const flatListRef = useRef<FlatList<Message>>(null);
  const msgCounterRef = useRef(0);

  const busy = uploading || sending;

  function nextId(): string {
    msgCounterRef.current += 1;
    return `${Date.now()}-${msgCounterRef.current}`;
  }

  function appendMessage(msg: Omit<Message, 'id'>): void {
    setMessages((prev) => [...prev, { ...msg, id: nextId() }]);
  }

  async function fetchDocuments(): Promise<void> {
    const configError = getApiConfigError();
    if (configError) {
      return;
    }

    const response = await fetch(`${API_URL}/documents`);
    if (!response.ok) {
      throw new Error(await extractErrorDetail(response));
    }
    const data = (await response.json()) as { documents?: unknown };
    if (Array.isArray(data.documents)) {
      setDocuments(data.documents.map((doc) => String(doc)));
    }
  }

  useEffect(() => {
    const configError = getApiConfigError();
    if (configError) {
      appendMessage({ role: 'error', text: configError });
      return;
    }

    fetchDocuments().catch((error: unknown) => {
      const text =
        error instanceof Error ? error.message : 'Failed to load documents.';
      appendMessage({ role: 'error', text: `Documents error: ${text}` });
    });
  }, []);

  useEffect(() => {
    if (messages.length > 0) {
      flatListRef.current?.scrollToEnd({ animated: true });
    }
  }, [messages.length, sending, uploading]);

  async function handleUpload(): Promise<void> {
    if (busy) {
      return;
    }

    const configError = getApiConfigError();
    if (configError) {
      appendMessage({ role: 'error', text: configError });
      return;
    }

    try {
      // Expo DocumentPicker docs: https://docs.expo.dev/versions/latest/sdk/documentpicker/
      const picked = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf', 'text/plain'],
        copyToCacheDirectory: true,
        multiple: false,
      });

      if (picked.canceled || !picked.assets || picked.assets.length === 0) {
        return;
      }

      const asset = picked.assets[0];
      setUploading(true);

      await uploadDocumentWithXhr(`${API_URL}/upload`, {
        uri: asset.uri,
        name: resolveUploadFilename(asset),
        type: resolveMimeType(asset),
      });

      await fetchDocuments();
    } catch (error: unknown) {
      const text =
        error instanceof Error ? error.message : 'Document upload failed.';
      appendMessage({ role: 'error', text: `Upload error: ${text}` });
    } finally {
      setUploading(false);
    }
  }

  async function handleSend(): Promise<void> {
    const query = input.trim();
    if (!query || busy) {
      return;
    }

    const configError = getApiConfigError();
    if (configError) {
      appendMessage({ role: 'error', text: configError });
      return;
    }

    setInput('');
    appendMessage({ role: 'user', text: query });
    setSending(true);

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query }),
      });

      if (!response.ok) {
        throw new Error(await extractErrorDetail(response));
      }

      const data = (await response.json()) as ChatApiResponse;
      appendMessage({
        role: 'assistant',
        text: data.answer ?? '',
        route: data.route,
        sources: Array.isArray(data.sources) ? data.sources : [],
        toolResult: data.tool_result ?? null,
      });
    } catch (error: unknown) {
      const text =
        error instanceof Error ? error.message : 'Chat request failed.';
      appendMessage({ role: 'error', text: `Error: ${text}` });
    } finally {
      setSending(false);
    }
  }

  function renderMessage({ item }: { item: Message }) {
    if (item.role === 'user') {
      return (
        <View style={[styles.bubble, styles.userBubble]}>
          <Text style={styles.userText}>{item.text}</Text>
        </View>
      );
    }

    if (item.role === 'error') {
      return (
        <View style={[styles.bubble, styles.errorBubble]}>
          <Text style={styles.errorText}>{item.text}</Text>
        </View>
      );
    }

    const hasSources = Boolean(item.sources && item.sources.length > 0);
    const hasToolResult = Boolean(item.toolResult);

    return (
      <View style={[styles.bubble, styles.assistantBubble]}>
        <Text style={styles.assistantText}>{item.text}</Text>

        <View style={styles.metaContainer}>
          {item.route ? (
            <Text style={styles.metaText}>Route: {item.route}</Text>
          ) : null}

          {hasSources ? (
            <Text style={styles.metaText}>
              Sources: {item.sources?.join(', ')}
            </Text>
          ) : null}

          {hasToolResult && item.toolResult ? (
            <View style={styles.toolBadge}>
              <Text style={styles.toolBadgeTitle}>
                Tool: {item.toolResult.tool}
              </Text>
              <Text style={styles.toolBadgeBody}>
                {formatToolResult(item.toolResult)}
              </Text>
            </View>
          ) : null}
        </View>
      </View>
    );
  }

  return (
    <SafeAreaView style={styles.safeArea} edges={['top', 'bottom', 'left', 'right']}>
      <KeyboardAvoidingView
        style={styles.container}
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      >
        <View style={styles.header}>
          <View style={styles.headerRow}>
            <Text style={styles.title}>AI Knowledge Assistant</Text>
            <Pressable
              style={[styles.uploadButton, busy && styles.disabledButton]}
              onPress={handleUpload}
              disabled={busy}
            >
              <Text style={styles.buttonText}>
                {uploading ? 'Uploading...' : 'Upload PDF/TXT'}
              </Text>
            </Pressable>
          </View>
          <Text style={styles.docsText} numberOfLines={2}>
            {documents.length > 0
              ? `Docs: ${documents.join(', ')}`
              : 'Docs: None uploaded'}
          </Text>
        </View>

        <FlatList
          ref={flatListRef}
          style={styles.chatList}
          contentContainerStyle={styles.chatContent}
          data={messages}
          keyExtractor={(item) => item.id}
          renderItem={renderMessage}
          keyboardShouldPersistTaps="handled"
          onContentSizeChange={() =>
            flatListRef.current?.scrollToEnd({ animated: true })
          }
          ListEmptyComponent={
            <Text style={styles.emptyText}>
              Upload a PDF or TXT file above, then ask a question, create a task,
              or ask for the date and time.
            </Text>
          }
          ListFooterComponent={
            uploading || sending ? (
              <Text style={styles.statusText}>
                {uploading ? 'Uploading document...' : 'Thinking...'}
              </Text>
            ) : undefined
          }
        />

        <View style={styles.footer}>
          <TextInput
            style={styles.input}
            value={input}
            onChangeText={setInput}
            placeholder="Ask a question..."
            placeholderTextColor="#777"
            editable={!busy}
            returnKeyType="send"
            onSubmitEditing={handleSend}
          />
          <Pressable
            style={[
              styles.sendButton,
              (busy || !input.trim()) && styles.disabledButton,
            ]}
            onPress={handleSend}
            disabled={busy || !input.trim()}
          >
            <Text style={styles.buttonText}>
              {sending ? 'Sending...' : 'Send'}
            </Text>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <AssistantScreen />
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#f7f8fa',
  },
  container: {
    flex: 1,
  },
  header: {
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: '#ffffff',
    borderBottomWidth: 1,
    borderBottomColor: '#e2e5ea',
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  title: {
    fontSize: 17,
    fontWeight: '700',
    color: '#111827',
    flexShrink: 1,
  },
  uploadButton: {
    backgroundColor: '#2563eb',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
  },
  docsText: {
    marginTop: 6,
    fontSize: 12,
    color: '#4b5563',
  },
  chatList: {
    flex: 1,
  },
  chatContent: {
    padding: 12,
    gap: 10,
    flexGrow: 1,
  },
  emptyText: {
    color: '#6b7280',
    fontSize: 14,
    textAlign: 'center',
    marginTop: 32,
    paddingHorizontal: 16,
  },
  statusText: {
    color: '#4b5563',
    fontSize: 13,
    fontStyle: 'italic',
    marginTop: 4,
  },
  bubble: {
    padding: 12,
    borderRadius: 10,
    maxWidth: '88%',
  },
  userBubble: {
    alignSelf: 'flex-end',
    backgroundColor: '#2563eb',
  },
  assistantBubble: {
    alignSelf: 'flex-start',
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: '#e2e5ea',
  },
  errorBubble: {
    alignSelf: 'flex-start',
    backgroundColor: '#fee2e2',
    borderWidth: 1,
    borderColor: '#fca5a5',
  },
  userText: {
    color: '#ffffff',
    fontSize: 15,
  },
  assistantText: {
    color: '#111827',
    fontSize: 15,
  },
  errorText: {
    color: '#991b1b',
    fontSize: 14,
  },
  metaContainer: {
    marginTop: 8,
    gap: 4,
  },
  metaText: {
    fontSize: 12,
    color: '#4b5563',
  },
  toolBadge: {
    marginTop: 4,
    padding: 8,
    borderRadius: 6,
    backgroundColor: '#eff6ff',
    borderWidth: 1,
    borderColor: '#bfdbfe',
  },
  toolBadgeTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: '#1d4ed8',
  },
  toolBadgeBody: {
    marginTop: 2,
    fontSize: 12,
    color: '#1e3a8a',
  },
  footer: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 10,
    gap: 8,
    backgroundColor: '#ffffff',
    borderTopWidth: 1,
    borderTopColor: '#e2e5ea',
  },
  input: {
    flex: 1,
    borderWidth: 1,
    borderColor: '#d1d5db',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 15,
    color: '#111827',
    backgroundColor: '#ffffff',
  },
  sendButton: {
    backgroundColor: '#2563eb',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 8,
  },
  disabledButton: {
    opacity: 0.5,
  },
  buttonText: {
    color: '#ffffff',
    fontWeight: '600',
    fontSize: 14,
  },
});
