import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  ApiError,
  createDataset,
  createDatasetExample,
  deleteDataset,
  deleteDatasetExample,
  importDatasetCsv,
  listDatasetExamples,
  listDatasets,
} from '../services/api'
import type { DatasetItem, ImportResult, Project } from '../types/api'

interface DatasetsPanelProps {
  token: string
  project: Project
  readOnly?: boolean
}

const inputClass =
  'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-indigo-500'

function errorMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error) {
    return 'Something went wrong. Please try again.'
  }
  return null
}

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function DatasetsPanel({ token, project, readOnly = false }: DatasetsPanelProps) {
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [selectedDatasetId, setSelectedDatasetId] = useState<string | null>(null)
  const [datasetName, setDatasetName] = useState('')
  const [datasetDescription, setDatasetDescription] = useState('')
  const [question, setQuestion] = useState('')
  const [expectedAnswer, setExpectedAnswer] = useState('')
  const [referenceContext, setReferenceContext] = useState('')
  const [metadataText, setMetadataText] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [importResult, setImportResult] = useState<ImportResult | null>(null)

  const datasetsQuery = useQuery({
    queryKey: ['datasets', token, project.id],
    queryFn: () => listDatasets(token, project.id),
  })
  const datasets = datasetsQuery.data ?? []
  const selectedDataset: DatasetItem | null =
    datasets.find((dataset) => dataset.id === selectedDatasetId) ?? null

  const examplesQuery = useQuery({
    queryKey: ['dataset-examples', token, selectedDatasetId],
    queryFn: () => listDatasetExamples(token, selectedDatasetId ?? ''),
    enabled: selectedDataset !== null,
  })
  const examples = examplesQuery.data ?? []

  const createDatasetMutation = useMutation({
    mutationFn: (payload: { name: string; description?: string }) =>
      createDataset(token, project.id, payload),
    onSuccess: (dataset) => {
      setDatasetName('')
      setDatasetDescription('')
      setSelectedDatasetId(dataset.id)
      void queryClient.invalidateQueries({
        queryKey: ['datasets', token, project.id],
      })
    },
  })

  const deleteDatasetMutation = useMutation({
    mutationFn: (datasetId: string) => deleteDataset(token, datasetId),
    onSuccess: (_data, datasetId) => {
      if (selectedDatasetId === datasetId) {
        setSelectedDatasetId(null)
        setImportResult(null)
      }
      void queryClient.invalidateQueries({
        queryKey: ['datasets', token, project.id],
      })
    },
  })

  const importMutation = useMutation({
    mutationFn: (file: File) =>
      importDatasetCsv(token, selectedDatasetId ?? '', file),
    onSuccess: (result) => {
      setImportResult(result)
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
      void queryClient.invalidateQueries({
        queryKey: ['datasets', token, project.id],
      })
      void queryClient.invalidateQueries({
        queryKey: ['dataset-examples', token, selectedDatasetId],
      })
    },
  })

  const createExampleMutation = useMutation({
    mutationFn: (payload: {
      question: string
      expected_answer: string
      reference_context?: string
      metadata?: Record<string, unknown>
    }) => createDatasetExample(token, selectedDatasetId ?? '', payload),
    onSuccess: () => {
      setQuestion('')
      setExpectedAnswer('')
      setReferenceContext('')
      setMetadataText('')
      setFormError(null)
      void queryClient.invalidateQueries({
        queryKey: ['dataset-examples', token, selectedDatasetId],
      })
      void queryClient.invalidateQueries({
        queryKey: ['datasets', token, project.id],
      })
    },
  })

  const deleteExampleMutation = useMutation({
    mutationFn: (exampleId: string) => deleteDatasetExample(token, exampleId),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ['dataset-examples', token, selectedDatasetId],
      })
      void queryClient.invalidateQueries({
        queryKey: ['datasets', token, project.id],
      })
    },
  })

  function handleCreateDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = datasetName.trim()
    if (name.length > 0) {
      createDatasetMutation.mutate({
        name,
        description: datasetDescription.trim() || undefined,
      })
    }
  }

  function handleImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const file = fileInputRef.current?.files?.[0]
    if (file) {
      importMutation.mutate(file)
    }
  }

  function handleCreateExample(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const questionValue = question.trim()
    const expectedValue = expectedAnswer.trim()
    if (questionValue.length === 0 || expectedValue.length === 0) {
      setFormError('Question and expected answer are required.')
      return
    }

    let metadata: Record<string, unknown> | undefined
    if (metadataText.trim().length > 0) {
      try {
        const parsed = JSON.parse(metadataText) as unknown
        if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setFormError('Metadata must be a JSON object.')
          return
        }
        metadata = parsed as Record<string, unknown>
      } catch {
        setFormError('Metadata must be valid JSON.')
        return
      }
    }

    setFormError(null)
    createExampleMutation.mutate({
      question: questionValue,
      expected_answer: expectedValue,
      reference_context: referenceContext.trim() || undefined,
      metadata,
    })
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
      <div>
        <h2 className="text-base font-semibold text-white">Datasets</h2>
        <p className="mt-1 text-sm text-slate-400">
          {project.name} · reusable question and expected-answer sets for evaluation
        </p>
      </div>

      <form className="mt-4 flex flex-wrap gap-2" onSubmit={handleCreateDataset}>
        <input
          className={`${inputClass} max-w-xs`}
          type="text"
          placeholder="New dataset name"
          maxLength={120}
          value={datasetName}
          onChange={(event) => setDatasetName(event.target.value)}
          disabled={readOnly}
        />
        <input
          className={`${inputClass} max-w-sm`}
          type="text"
          placeholder="Description (optional)"
          maxLength={2000}
          value={datasetDescription}
          onChange={(event) => setDatasetDescription(event.target.value)}
          disabled={readOnly}
        />
        <button
          type="submit"
          disabled={
            readOnly || createDatasetMutation.isPending || datasetName.trim().length === 0
          }
          className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {readOnly ? 'Read-only' : 'Add dataset'}
        </button>
      </form>
      {readOnly ? (
        <p className="mt-2 text-xs text-amber-300/80">
          Dataset and example editing is disabled in the demo; seeded datasets are shown
          below.
        </p>
      ) : null}

      {errorMessage(createDatasetMutation.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(createDatasetMutation.error)}
        </p>
      ) : null}
      {errorMessage(deleteDatasetMutation.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(deleteDatasetMutation.error)}
        </p>
      ) : null}
      {errorMessage(datasetsQuery.error) ? (
        <p className="mt-3 text-sm text-rose-300">
          {errorMessage(datasetsQuery.error)}
        </p>
      ) : null}

      <div className="mt-4 space-y-2">
        {datasetsQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading datasets…</p>
        ) : null}

        {!datasetsQuery.isLoading && datasets.length === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
            No datasets yet. Create one and import a CSV to get started.
          </p>
        ) : null}

        {datasets.map((dataset) => {
          const active = dataset.id === selectedDatasetId
          return (
            <article
              key={dataset.id}
              className={[
                'rounded-lg border p-4',
                active
                  ? 'border-indigo-500/60 bg-indigo-500/10'
                  : 'border-slate-800 bg-slate-950/40',
              ].join(' ')}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-medium text-white">{dataset.name}</h3>
                  {dataset.description ? (
                    <p className="mt-1 text-sm text-slate-400">{dataset.description}</p>
                  ) : null}
                  <p className="mt-1 text-xs text-slate-500">
                    {dataset.example_count} examples · updated {formatDate(dataset.updated_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedDatasetId(active ? null : dataset.id)
                      setImportResult(null)
                    }}
                    className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-indigo-500/60 hover:text-indigo-300"
                  >
                    {active ? 'Close' : 'Open'}
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteDatasetMutation.mutate(dataset.id)}
                    disabled={readOnly || deleteDatasetMutation.isPending}
                    className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-rose-500/60 hover:text-rose-300 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    Delete
                  </button>
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {selectedDataset ? (
        <div className="mt-5 space-y-4 rounded-lg border border-slate-800 bg-slate-950/40 p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">{selectedDataset.name}</h3>
            <p className="text-xs text-slate-500">{selectedDataset.example_count} examples</p>
          </div>

          {readOnly ? (
            <p className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-amber-300/80">
              CSV import and example editing are disabled in the read-only demo.
            </p>
          ) : (
            <form
              className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3"
              onSubmit={handleImport}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                className="max-w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-300 file:mr-3 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:text-xs file:text-slate-200"
              />
              <button
                type="submit"
                disabled={importMutation.isPending}
                className="rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {importMutation.isPending ? 'Importing…' : 'Import CSV'}
              </button>
              <p className="text-xs text-slate-500">
                Columns: question, expected_answer, reference_context, metadata
              </p>
            </form>
          )}

          {errorMessage(importMutation.error) ? (
            <p className="text-sm text-rose-300">{errorMessage(importMutation.error)}</p>
          ) : null}

          {importResult ? (
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-sm text-slate-200">
                Imported {importResult.imported} of {importResult.total_rows} rows
                {' · '}
                {importResult.skipped_duplicates} duplicates skipped
                {' · '}
                {importResult.invalid_row_count} invalid
              </p>
              {importResult.invalid_rows.length > 0 ? (
                <div className="mt-2 max-h-40 space-y-1 overflow-y-auto">
                  {importResult.invalid_rows.map((row) => (
                    <p key={`${row.row}-${row.error}`} className="text-xs text-rose-300">
                      Row {row.row}: {row.error}
                    </p>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}

          {!readOnly ? (
            <form className="space-y-2" onSubmit={handleCreateExample}>
              <p className="text-xs uppercase tracking-wide text-slate-500">
                Add an example
              </p>
              <textarea
                className={`${inputClass} min-h-16 resize-y`}
                placeholder="Question"
                maxLength={4000}
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
              />
              <textarea
                className={`${inputClass} min-h-16 resize-y`}
                placeholder="Expected answer"
                maxLength={10000}
                value={expectedAnswer}
                onChange={(event) => setExpectedAnswer(event.target.value)}
              />
              <textarea
                className={`${inputClass} min-h-16 resize-y`}
                placeholder="Reference context (optional)"
                maxLength={20000}
                value={referenceContext}
                onChange={(event) => setReferenceContext(event.target.value)}
              />
              <input
                className={inputClass}
                type="text"
                placeholder='Metadata JSON (optional), e.g. {"source": "docs"}'
                value={metadataText}
                onChange={(event) => setMetadataText(event.target.value)}
              />
              <div className="flex items-center justify-between gap-3">
                {formError ? (
                  <p className="text-sm text-rose-300">{formError}</p>
                ) : (
                  <p className="text-xs text-slate-500">
                    Examples are stored immediately and reusable by experiments.
                  </p>
                )}
                <button
                  type="submit"
                  disabled={
                    createExampleMutation.isPending ||
                    question.trim().length === 0 ||
                    expectedAnswer.trim().length === 0
                  }
                  className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {createExampleMutation.isPending ? 'Adding…' : 'Add example'}
                </button>
              </div>
            </form>
          ) : null}

          {errorMessage(createExampleMutation.error) ? (
            <p className="text-sm text-rose-300">
              {errorMessage(createExampleMutation.error)}
            </p>
          ) : null}
          {errorMessage(deleteExampleMutation.error) ? (
            <p className="text-sm text-rose-300">
              {errorMessage(deleteExampleMutation.error)}
            </p>
          ) : null}
          {errorMessage(examplesQuery.error) ? (
            <p className="text-sm text-rose-300">{errorMessage(examplesQuery.error)}</p>
          ) : null}

          <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
            {examplesQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading examples…</p>
            ) : null}
            {!examplesQuery.isLoading && examples.length === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
                No examples yet. Import a CSV or add one above.
              </p>
            ) : null}
            {examples.map((example, index) => (
              <article
                key={example.id}
                className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="text-sm font-medium text-slate-200">
                    {index + 1}. {example.question}
                  </p>
                  <button
                    type="button"
                    onClick={() => deleteExampleMutation.mutate(example.id)}
                    disabled={readOnly || deleteExampleMutation.isPending}
                    className="rounded-md border border-slate-700 px-2 py-0.5 text-xs text-slate-400 transition-colors hover:border-rose-500/60 hover:text-rose-300 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    Delete
                  </button>
                </div>
                <p className="mt-1 whitespace-pre-wrap text-xs text-emerald-200/80">
                  {example.expected_answer}
                </p>
                {example.reference_context ? (
                  <p className="mt-1 whitespace-pre-wrap text-xs text-slate-500">
                    Reference: {example.reference_context}
                  </p>
                ) : null}
                {Object.keys(example.metadata).length > 0 ? (
                  <p className="mt-1 text-[11px] text-slate-500">
                    Metadata: {JSON.stringify(example.metadata)}
                  </p>
                ) : null}
              </article>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  )
}
