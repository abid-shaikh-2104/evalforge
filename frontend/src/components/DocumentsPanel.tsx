import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  ApiError,
  deleteDocument,
  listDocumentChunks,
  listDocuments,
  uploadDocument,
} from '../services/api'
import type { DocumentItem, Project } from '../types/api'

interface DocumentsPanelProps {
  token: string
  project: Project
  onClose: () => void
  readOnly?: boolean
}

const STATUS_STYLES: Record<string, string> = {
  pending: 'border-slate-600 bg-slate-800/60 text-slate-300',
  processing: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  indexed: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  failed: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function errorMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error) {
    return 'Something went wrong. Please try again.'
  }
  return null
}

function statusClass(status: string): string {
  return STATUS_STYLES[status] ?? STATUS_STYLES.pending
}

export function DocumentsPanel({ token, project, onClose, readOnly = false }: DocumentsPanelProps) {
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const documentsQuery = useQuery({
    queryKey: ['documents', token, project.id],
    queryFn: () => listDocuments(token, project.id),
    refetchInterval: 4000,
  })

  const documents = documentsQuery.data ?? []
  const hasActive = documents.some(
    (document) =>
      document.status === 'pending' || document.status === 'processing',
  )

  const chunksQuery = useQuery({
    queryKey: ['document-chunks', token, expandedId],
    queryFn: () => listDocumentChunks(token, expandedId ?? ''),
    enabled: expandedId !== null,
  })

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadDocument(token, project.id, file),
    onSuccess: () => {
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
      void queryClient.invalidateQueries({
        queryKey: ['documents', token, project.id],
      })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (documentId: string) => deleteDocument(token, documentId),
    onSuccess: (_data, documentId) => {
      if (expandedId === documentId) {
        setExpandedId(null)
      }
      void queryClient.invalidateQueries({
        queryKey: ['documents', token, project.id],
      })
    },
  })

  function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const file = fileInputRef.current?.files?.[0]
    if (file) {
      uploadMutation.mutate(file)
    }
  }

  function handleDelete(document: DocumentItem) {
    deleteMutation.mutate(document.id)
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">Documents</h2>
          <p className="mt-1 text-sm text-slate-400">
            {project.name} · PDF and TXT, processed into chunks by the worker
            {hasActive ? ' · processing…' : ''}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-slate-500 hover:text-white"
        >
          Close
        </button>
      </div>

      <form className="mt-4 flex flex-wrap items-center gap-2" onSubmit={handleUpload}>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.txt"
          disabled={readOnly}
          className="max-w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-300 file:mr-3 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:text-xs file:text-slate-200 disabled:cursor-not-allowed disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={readOnly || uploadMutation.isPending}
          className="rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {readOnly ? 'Read-only' : uploadMutation.isPending ? 'Uploading…' : 'Upload'}
        </button>
        {readOnly ? (
          <p className="text-xs text-amber-300/80">
            Uploads are disabled in the demo; seeded documents and chunks are shown below.
          </p>
        ) : null}
      </form>

      {errorMessage(uploadMutation.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(uploadMutation.error)}
        </p>
      ) : null}

      {errorMessage(deleteMutation.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(deleteMutation.error)}
        </p>
      ) : null}

      {errorMessage(documentsQuery.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(documentsQuery.error)}
        </p>
      ) : null}

      <div className="mt-4 space-y-3">
        {documentsQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading documents…</p>
        ) : null}

        {!documentsQuery.isLoading && documents.length === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-700 px-4 py-8 text-center text-sm text-slate-500">
            No documents yet. Upload a PDF or TXT file to start indexing.
          </p>
        ) : null}

        {documents.map((document) => (
          <article
            key={document.id}
            className="rounded-lg border border-slate-800 bg-slate-950/40 p-4"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-medium text-white">{document.filename}</h3>
                  <span
                    className={[
                      'rounded-full border px-2 py-0.5 text-[11px] font-medium',
                      statusClass(document.status),
                    ].join(' ')}
                  >
                    {document.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {formatBytes(document.size_bytes)} · {document.chunk_count} chunks
                </p>
                {document.error ? (
                  <p className="mt-2 text-xs text-rose-300">{document.error}</p>
                ) : null}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    setExpandedId(
                      expandedId === document.id ? null : document.id,
                    )
                  }
                  disabled={document.chunk_count === 0}
                  className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-slate-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {expandedId === document.id ? 'Hide chunks' : 'View chunks'}
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(document)}
                  disabled={readOnly || deleteMutation.isPending}
                  className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-rose-500/60 hover:text-rose-300 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Delete
                </button>
              </div>
            </div>

            {expandedId === document.id ? (
              <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                {chunksQuery.isLoading ? (
                  <p className="text-xs text-slate-500">Loading chunks…</p>
                ) : null}
                {chunksQuery.data && chunksQuery.data.length > 0 ? (
                  <div className="max-h-64 space-y-3 overflow-y-auto pr-1">
                    {chunksQuery.data.map((chunk) => (
                      <div key={chunk.id}>
                        <p className="text-[11px] uppercase tracking-wide text-slate-500">
                          Chunk {chunk.chunk_index + 1} · {chunk.char_count} chars
                        </p>
                        <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-slate-300">
                          {chunk.content}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : null}
                {!chunksQuery.isLoading &&
                chunksQuery.data &&
                chunksQuery.data.length === 0 ? (
                  <p className="text-xs text-slate-500">No chunks yet.</p>
                ) : null}
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </section>
  )
}
