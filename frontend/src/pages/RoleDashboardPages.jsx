import { Link } from 'react-router-dom'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CircleHelp, FileUp, RefreshCw, ShieldCheck } from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { PageContainer } from '@/components/shared/PageContainer'
import { PageHeading } from '@/components/shared/PageHeading'
import { Loading } from '@/components/shared/Loading'
import { StateView } from '@/components/shared/StateView'
import { usePortalQuery } from '@/hooks/usePortalQuery'
import { useAuth } from '@/contexts/AuthContext'
import { service } from '@/services'

function PortalUnavailable({ role, title, capability }) {
  return <PageContainer>
    <PageHeading eyebrow={`${role} workspace`} title={title} description={`This workspace requires ${capability}. The current FastAPI backend does not expose that capability.`} />
    <Card className="max-w-3xl border-slate-200 shadow-none">
      <CardContent className="flex gap-4 p-5 sm:p-6">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-card bg-clinic text-navy"><ShieldCheck size={20} /></span>
        <div>
          <h2 className="font-semibold text-navy">No records are available here</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">This view does not use placeholder accounts or screening data. Ask the system administrator to add the required backend endpoint and authorization checks before enabling it.</p>
          <Link to="/help" className="mt-4 inline-flex h-10 items-center justify-center gap-2 rounded-control border border-input bg-white px-4 text-sm font-semibold text-navy transition hover:bg-clinic"><CircleHelp size={16} /> Backend support details</Link>
        </div>
      </CardContent>
    </Card>
  </PageContainer>
}

export function DoctorDashboardPage() {
  const query = usePortalQuery('doctor-review-overview', (user, signal) => service.getReviews(user, { review_status: 'UNREVIEWED', limit: 1 }, signal))
  if (query.isLoading) return <PageContainer><Loading label="Loading assigned review summary" /></PageContainer>
  if (query.isError) return <PageContainer><StateView title="Review queue could not load" message={query.error.message} kind="error" action="Try again" onAction={query.refetch} /></PageContainer>
  return <PageContainer><PageHeading eyebrow="Doctor workspace" title="Clinical review overview" description="Only screenings assigned to your authenticated doctor account are included." action={<Link to="/portal/doctor/reviews" className="inline-flex h-10 items-center gap-2 rounded-control bg-teal px-4 text-sm font-semibold text-white">Open review queue</Link>} /><Card className="max-w-xl border-slate-200 shadow-none"><CardContent className="p-5"><p className="text-sm text-slate-600">Pending assigned screenings</p><p className="mt-2 text-3xl font-bold text-navy">{query.data.total}</p><p className="mt-3 text-xs leading-5 text-slate-500">Priority labels derive from the stored model grade and support queue organization. They are not validated clinical urgency scores.</p></CardContent></Card></PageContainer>
}

export function DoctorPatientsPage() {
  return <PortalUnavailable role="Doctor" title="Patient directory" capability="a role-restricted patient directory endpoint" />
}

export function AdminDashboardPage() {
  const query = usePortalQuery('admin-system-status', (user, signal) => service.getAdminOverview(user, signal))
  if (query.isLoading) return <PageContainer><Loading label="Checking system status" /></PageContainer>
  if (query.isError) return <PageContainer><StateView title="System status unavailable" message={query.error.message} kind="error" action="Try again" onAction={query.refetch} /></PageContainer>
  return <PageContainer><PageHeading eyebrow="Administrator workspace" title="System status" description="Live health check returned by the FastAPI service." /><Card className="max-w-xl border-slate-200 shadow-none"><CardContent className="space-y-3 p-5"><p><strong>API status:</strong> {query.data.status || 'Not returned'}</p><p><strong>Database:</strong> {query.data.database || 'Not returned'}</p><p className="text-sm leading-6 text-slate-600">This endpoint reports service/database reachability only. It does not provide user counts, model metrics, or audit activity.</p></CardContent></Card></PageContainer>
}

export function AdminUsersPage() {
  return <PortalUnavailable role="Admin" title="User management" capability="authorized user management APIs" />
}

export function AdminInfoPage({ title = 'System information' }) {
  return <PortalUnavailable role="Admin" title={title} capability="an administrative system information endpoint" />
}

export function AdminKnowledgePage() {
  const { user } = useAuth()
  const client = useQueryClient()
  const query = usePortalQuery('admin-knowledge', (account, signal) => service.getKnowledgeDocuments(account, signal))
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const [file, setFile] = useState(null)
  const [form, setForm] = useState({ title: '', document_type: 'GUIDELINE', source_name: '', source_url: '', publication_date: '', document_version: '', description: '' })
  const updateForm = (event) => setForm((previous) => ({ ...previous, [event.target.name]: event.target.value }))
  const submit = async (event) => {
    event.preventDefault(); setError(''); setWorking(true)
    try {
      await service.uploadKnowledgeDocument(user, { ...form, file })
      setForm({ title: '', document_type: 'GUIDELINE', source_name: '', source_url: '', publication_date: '', document_version: '', description: '' }); setFile(null)
      event.target.reset()
      await client.invalidateQueries({ queryKey: ['admin-knowledge', user.id] })
    } catch (requestError) { setError(requestError.message) } finally { setWorking(false) }
  }
  const changeDocument = async (action, document) => {
    if (action === 'archive' && !window.confirm(`Archive “${document.title}”?`)) return
    setError(''); setWorking(true)
    try {
      if (action === 'approve') await service.approveKnowledgeDocument(user, document.id)
      if (action === 'reprocess') await service.reprocessKnowledgeDocument(user, document.id)
      if (action === 'archive') await service.archiveKnowledgeDocument(user, document.id)
      await client.invalidateQueries({ queryKey: ['admin-knowledge', user.id] })
    } catch (requestError) { setError(requestError.message) } finally { setWorking(false) }
  }
  const input = 'mt-1 h-10 w-full rounded-control border border-input bg-white px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-teal'
  return <PageContainer><PageHeading eyebrow="Administrator workspace" title="Knowledge documents" description="Upload and manage medical reference documents used by the backend report retrieval pipeline. Only processed documents can be approved." />
    <Card className="mb-5 border-slate-200 shadow-none"><CardContent className="p-5"><h2 className="mb-4 font-semibold text-navy">Upload a reference</h2><form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <label className="text-xs font-semibold text-slate-600">Title<input className={input} required maxLength={500} name="title" value={form.title} onChange={updateForm} /></label>
      <label className="text-xs font-semibold text-slate-600">Document type<select className={input} name="document_type" value={form.document_type} onChange={updateForm}><option>GUIDELINE</option><option>RESEARCH_PAPER</option><option>MEDICAL_REFERENCE</option><option>OTHER</option></select></label>
      <label className="text-xs font-semibold text-slate-600">Source name<input className={input} name="source_name" value={form.source_name} onChange={updateForm} /></label>
      <label className="text-xs font-semibold text-slate-600">Source URL<input type="url" className={input} name="source_url" value={form.source_url} onChange={updateForm} /></label>
      <label className="text-xs font-semibold text-slate-600">Publication date<input type="date" className={input} name="publication_date" value={form.publication_date} onChange={updateForm} /></label>
      <label className="text-xs font-semibold text-slate-600">Version<input className={input} name="document_version" value={form.document_version} onChange={updateForm} /></label>
      <label className="text-xs font-semibold text-slate-600 sm:col-span-2">Description<input className={input} name="description" value={form.description} onChange={updateForm} /></label>
      <label className="text-xs font-semibold text-slate-600">File (PDF, DOCX, or TXT)<input className={`${input} py-2`} type="file" accept=".pdf,.docx,.txt" required onChange={(event) => setFile(event.target.files?.[0] || null)} /></label>
      {error && <p role="alert" className="sm:col-span-3 text-sm text-rose-700">{error}</p>}
      <div className="sm:col-span-3"><Button type="submit" disabled={working || !file}><FileUp size={15} />{working ? 'Processing upload…' : 'Upload and process'}</Button></div>
    </form></CardContent></Card>
    {query.isLoading ? <Loading label="Loading knowledge documents" /> : query.isError ? <StateView title="Knowledge documents could not load" message={query.error.message} kind="error" action="Try again" onAction={query.refetch} /> : query.data.length === 0 ? <StateView title="No knowledge documents" message="The backend returned no knowledge documents for this administrator account." /> : <div className="space-y-3">{query.data.map((document) => <Card key={document.id} className="border-slate-200 shadow-none"><CardContent className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between"><div className="min-w-0"><h2 className="font-semibold text-navy">{document.title}</h2><p className="mt-1 text-xs text-slate-600">{document.source_name || 'Source not provided'} · {document.source_type} · {document.status} · {document.verification_status} · {document.is_active ? 'Active' : 'Archived'}</p><p className="mt-1 break-all text-[11px] text-slate-500">Ingestion version {document.current_ingestion_version} · {document.id}</p></div><div className="flex flex-wrap gap-2">{document.status === 'PROCESSED' && document.verification_status !== 'APPROVED' && <Button size="sm" disabled={working} onClick={() => changeDocument('approve', document)}>Approve</Button>}<Button size="sm" variant="outline" disabled={working} onClick={() => changeDocument('reprocess', document)}><RefreshCw size={14} />Reprocess</Button>{document.is_active && <Button size="sm" variant="outline" disabled={working} onClick={() => changeDocument('archive', document)}>Archive</Button>}</div></CardContent></Card>)}</div>}
  </PageContainer>
}

export function AdminClinicalAccessPage() {
  const { user } = useAuth()
  const client = useQueryClient()
  const options = usePortalQuery('clinical-access-options', (account, signal) => service.getClinicalAccessOptions(account, signal))
  const grants = usePortalQuery('clinical-access-grants', (account, signal) => service.getClinicalAccessGrants(account, signal))
  const [selection, setSelection] = useState({ doctor_user_id: '', patient_id: '', grant_reason: '' })
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const refresh = async () => Promise.all([
    client.invalidateQueries({ queryKey: ['clinical-access-grants', user.id] }),
    client.invalidateQueries({ queryKey: ['clinical-access-options', user.id] }),
  ])
  const submit = async (event) => {
    event.preventDefault(); setError(''); setWorking(true)
    try {
      await service.createClinicalAccessGrant(user, selection)
      setSelection({ doctor_user_id: '', patient_id: '', grant_reason: '' })
      await refresh()
    } catch (requestError) { setError(requestError.message) } finally { setWorking(false) }
  }
  const revoke = async (grant) => {
    if (!window.confirm(`Revoke ${grant.doctor_name}’s access to ${grant.patient_reference}?`)) return
    setError(''); setWorking(true)
    try { await service.revokeClinicalAccessGrant(user, grant.id); await refresh() }
    catch (requestError) { setError(requestError.message) } finally { setWorking(false) }
  }
  const input = 'mt-1 h-10 w-full rounded-control border border-input bg-white px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-teal'
  return <PageContainer><PageHeading eyebrow="Administrator workspace" title="Doctor patient access" description="Grant or revoke doctor access to patient records. Each grant records the administrator, reason, time, and any later revocation." />
    <Card className="mb-5 border-slate-200 shadow-none"><CardContent className="p-5"><h2 className="mb-4 font-semibold text-navy">Create access grant</h2>{options.isLoading ? <Loading label="Loading doctors and patient references" /> : options.isError ? <StateView title="Access options unavailable" message={options.error.message} kind="error" action="Try again" onAction={options.refetch} /> : <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2"><label className="text-xs font-semibold text-slate-600">Doctor<select required className={input} value={selection.doctor_user_id} onChange={(event) => setSelection((value) => ({ ...value, doctor_user_id: event.target.value }))}><option value="">Choose an active doctor</option>{options.data.doctors.map((doctor) => <option key={doctor.doctor_user_id} value={doctor.doctor_user_id}>{doctor.doctor_name} · {doctor.doctor_email}</option>)}</select></label><label className="text-xs font-semibold text-slate-600">Patient reference<select required className={input} value={selection.patient_id} onChange={(event) => setSelection((value) => ({ ...value, patient_id: event.target.value }))}><option value="">Choose a patient</option>{options.data.patients.map((patient) => <option key={patient.patient_id} value={patient.patient_id}>{patient.patient_reference} · {patient.patient_name} · {patient.patient_email}</option>)}</select></label><label className="text-xs font-semibold text-slate-600 sm:col-span-2">Access reason<input required minLength={3} maxLength={500} className={input} value={selection.grant_reason} onChange={(event) => setSelection((value) => ({ ...value, grant_reason: event.target.value }))} placeholder="Care relationship or assignment reason" /></label>{error && <p role="alert" className="sm:col-span-2 text-sm text-rose-700">{error}</p>}<div className="sm:col-span-2"><Button disabled={working || !options.data.doctors.length || !options.data.patients.length}>{working ? 'Saving access grant…' : 'Grant access'}</Button></div>{!options.data.doctors.length && <p className="sm:col-span-2 text-xs text-amber-800">No active doctor accounts were returned. Doctor accounts must be provisioned by the system administrator.</p>}</form>}</CardContent></Card>
    {grants.isLoading ? <Loading label="Loading active access grants" /> : grants.isError ? <StateView title="Access grants unavailable" message={grants.error.message} kind="error" action="Try again" onAction={grants.refetch} /> : grants.data.length === 0 ? <StateView title="No active doctor access grants" message="Doctors will see an empty review queue until an administrator explicitly assigns patient access." /> : <div className="space-y-3">{grants.data.map((grant) => <Card key={grant.id} className="border-slate-200 shadow-none"><CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"><div><p className="font-semibold text-navy">{grant.doctor_name} → {grant.patient_reference}</p><p className="mt-1 text-xs leading-5 text-slate-600">{grant.grant_reason} · Granted {new Date(grant.granted_at).toLocaleString()} · Admin {grant.granted_by_admin_user_id}</p></div><Button variant="outline" disabled={working} onClick={() => revoke(grant)}>Revoke access</Button></CardContent></Card>)}</div>}
  </PageContainer>
}
