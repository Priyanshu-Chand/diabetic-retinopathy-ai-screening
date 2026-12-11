import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Activity, ArrowLeft, ArrowRight, Check, ChevronLeft, ChevronRight, Download, FileClock, Files, GitCompareArrows, LoaderCircle, Plus, Printer, ShieldCheck, UploadCloud } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { PageContainer } from '@/components/shared/PageContainer'
import { PageHeading } from '@/components/shared/PageHeading'
import { StateView } from '@/components/shared/StateView'
import { Loading } from '@/components/shared/Loading'
import { ImagePreview } from '@/components/shared/ImagePreview'
import { StatusBadge } from '@/components/shared/StatusBadge'
import { ScreeningTable } from '@/components/shared/ScreeningTable'
import { gradeBadgeClass, gradeFor, probabilityEntries, DR_GRADES } from '@/constants/screening'
import { useAuth } from '@/contexts/AuthContext'
import { usePortalQuery } from '@/hooks/usePortalQuery'
import { usePrivateImage } from '@/hooks/usePrivateImage'
import { service } from '@/services'

const prettyDate = (date) => date ? new Date(date).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : 'Not recorded'
const errorBlock = (error, retry) => <StateView title="This information could not be loaded" message={error?.message || 'Please try again.'} kind="error" action="Try again" onAction={retry} />

function ComparisonImage({ record }) {
  const source = usePrivateImage(record.originalImageUrl)
  return <ImagePreview src={source} label={source ? 'Uploaded retinal image' : 'Image unavailable'} alt={record.imageName || 'Screening image'} />
}

export function ScreeningHistoryPage() {
  const { data = [], isLoading, isError, error, refetch } = usePortalQuery('screening-history', (user, signal) => service.getScreenings(user, signal))
  const [search, setSearch] = useState('')
  const [eye, setEye] = useState('ALL')
  const [grade, setGrade] = useState('ALL')
  const [review, setReview] = useState('ALL')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [sort, setSort] = useState('newest')
  const [page, setPage] = useState(1)
  if (isLoading) return <PageContainer><Loading label="Loading screening history" /></PageContainer>
  if (isError) return <PageContainer>{errorBlock(error, refetch)}</PageContainer>
  const filtered = data.filter((item) => {
    const recordDate = new Date(item.date).toISOString().slice(0, 10)
    return (!search || item.id.toLowerCase().includes(search.toLowerCase())) && (eye === 'ALL' || item.eyeSide === eye) && (grade === 'ALL' || String(item.grade) === grade) && (review === 'ALL' || item.reviewStatus === review) && (!dateFrom || recordDate >= dateFrom) && (!dateTo || recordDate <= dateTo)
  }).sort((a, b) => sort === 'newest' ? new Date(b.date) - new Date(a.date) : new Date(a.date) - new Date(b.date))
  const perPage = 6
  const pageCount = Math.max(1, Math.ceil(filtered.length / perPage))
  const shown = filtered.slice((page - 1) * perPage, page * perPage)
  return <PageContainer><PageHeading eyebrow="Patient workspace" title="Screening history" description="Each screening remains a separate record. Filters apply only to this account." action={<Link to="/portal/patient/upload" className="inline-flex h-10 items-center gap-2 rounded-control bg-teal px-4 text-sm font-semibold text-white hover:bg-teal/90"><Plus size={16} /> Add screening</Link>} />
    <Card className="mb-5 border-slate-200 shadow-none"><CardContent className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-7">
      <label className="text-xs font-semibold text-slate-600 xl:col-span-2">Search screening ID<input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1) }} placeholder="Search by ID" className="mt-1.5 h-10 w-full rounded-control border border-input px-3 text-sm font-normal text-slate-800 outline-none focus-visible:ring-2 focus-visible:ring-ring" /></label>
      <label className="text-xs font-semibold text-slate-600">Eye<select value={eye} onChange={(event) => setEye(event.target.value)} className="mt-1.5 h-10 w-full rounded-control border border-input bg-white px-3 text-sm font-normal"><option value="ALL">Both eyes</option><option>LEFT</option><option>RIGHT</option><option>UNKNOWN</option></select></label>
      <label className="text-xs font-semibold text-slate-600">Grade<select value={grade} onChange={(event) => setGrade(event.target.value)} className="mt-1.5 h-10 w-full rounded-control border border-input bg-white px-3 text-sm font-normal"><option value="ALL">All grades</option>{DR_GRADES.map((item) => <option key={item.grade} value={item.grade}>{item.grade} · {item.short}</option>)}</select></label>
      <label className="text-xs font-semibold text-slate-600">Review status<select value={review} onChange={(event) => setReview(event.target.value)} className="mt-1.5 h-10 w-full rounded-control border border-input bg-white px-3 text-sm font-normal"><option value="ALL">Any status</option><option value="REVIEWED">Reviewed</option><option value="UNREVIEWED">Not reviewed</option><option value="IN_REVIEW">In review</option></select></label>
      <label className="text-xs font-semibold text-slate-600">From date<input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} className="mt-1.5 h-10 w-full rounded-control border border-input bg-white px-2 text-xs font-normal" /></label>
      <label className="text-xs font-semibold text-slate-600">To date<input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} className="mt-1.5 h-10 w-full rounded-control border border-input bg-white px-2 text-xs font-normal" /></label>
    </CardContent></Card>
    <Card className="border-slate-200 shadow-none"><CardHeader className="flex-row items-center justify-between"><CardTitle className="text-base text-navy">{filtered.length} record{filtered.length === 1 ? '' : 's'}</CardTitle><label className="flex items-center gap-2 text-xs font-semibold text-slate-600">Sort <select value={sort} onChange={(event) => setSort(event.target.value)} className="rounded-control border border-input bg-white px-2 py-1.5"><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label></CardHeader><CardContent className="pt-0"><ScreeningTable records={shown} /><div className="flex items-center justify-between border-t border-slate-100 pt-4 text-xs text-slate-500"><span>Page {page} of {pageCount}</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((value) => Math.max(1, value - 1))}><ChevronLeft size={15} /> Previous</Button><Button size="sm" variant="outline" disabled={page >= pageCount} onClick={() => setPage((value) => Math.min(pageCount, value + 1))}>Next <ChevronRight size={15} /></Button></div></div></CardContent></Card>
  </PageContainer>
}

export function ScreeningDetailPage() {
  const { screeningId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const location = useLocation()
  const query = useQuery({ queryKey: ['screening', user?.id, screeningId], queryFn: ({ signal }) => service.getScreening(user, screeningId, signal), enabled: Boolean(user && screeningId) })
  const patientReviewQuery = useQuery({ queryKey: ['patient-review-summary', user?.id, screeningId], queryFn: ({ signal }) => service.getPatientReviewSummaries(user, signal), enabled: Boolean(user?.role === 'PATIENT' && screeningId) })
  const record = query.data
  const [predictionWorking, setPredictionWorking] = useState(false)
  const [predictionError, setPredictionError] = useState('')
  const [reportWorking, setReportWorking] = useState(false)
  const [reportError, setReportError] = useState('')
  const [expandedImage, setExpandedImage] = useState(null)
  const original = usePrivateImage(record?.originalImageUrl)
  const gradcam = usePrivateImage(record?.gradcamUrl)
  useEffect(() => {
    if (!expandedImage) return undefined
    const closeOnEscape = (event) => { if (event.key === 'Escape') setExpandedImage(null) }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [expandedImage])
  if (query.isLoading) return <PageContainer><Loading label="Loading screening details" /></PageContainer>
  if (query.isError) return <PageContainer>{errorBlock(query.error, query.refetch)}</PageContainer>
  const grade = gradeFor(record.grade)
  const patientReview = patientReviewQuery.data?.find((item) => item.prediction_id === record.id)
  const probabilities = probabilityEntries(record.probabilities)
  const runPrediction = async () => {
    setPredictionWorking(true)
    setPredictionError('')
    try {
      await service.createPrediction(user, record.imageId)
      await queryClient.invalidateQueries({ queryKey: ['screening', user.id, screeningId] })
      await queryClient.invalidateQueries({ queryKey: ['screening-history', user.id] })
      await queryClient.invalidateQueries({ queryKey: ['patient-dashboard', user.id] })
    } catch (requestError) {
      setPredictionError(requestError.message)
    } finally {
      setPredictionWorking(false)
    }
  }
  const generateReport = async () => {
    setReportWorking(true)
    setReportError('')
    try {
      const report = await service.generateReport(user, record.id)
      await queryClient.invalidateQueries({ queryKey: ['patient-reports', user.id] })
      navigate(`/portal/patient/reports/${report.id}`)
    } catch (requestError) {
      setReportError(requestError.message)
    } finally {
      setReportWorking(false)
    }
  }

  return <PageContainer><Link to={user.role === 'DOCTOR' ? '/portal/doctor/reviews' : '/portal/patient/history'} className="mb-5 inline-flex items-center gap-2 text-sm font-semibold text-teal hover:underline"><ArrowLeft size={16} /> Back to history</Link>
    <PageHeading eyebrow="Screening record" title={record.id} description={`${prettyDate(record.date)} · ${record.eyeSide || 'Unknown'} eye`} action={<div className="flex flex-wrap gap-2">{user.role === 'PATIENT' && !record.predictionPending && record.grade !== null && record.grade !== undefined && <Button variant="outline" disabled={reportWorking} onClick={generateReport}><Files size={15} />{reportWorking ? 'Generating report…' : 'Generate AI report'}</Button>}<button type="button" onClick={() => window.print()} className="inline-flex h-10 items-center gap-2 rounded-control border border-slate-200 bg-white px-4 text-sm font-semibold text-navy hover:bg-slate-50"><Printer size={16} /> Print summary</button></div>} />
    {reportError && <p role="alert" className="mb-4 text-sm text-rose-700">{reportError}</p>}
    {location.state?.uploadNotice && <div role="status" className="mb-5 rounded-control border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-950">{location.state.uploadNotice}</div>}
    <div className="mb-5 rounded-control border border-rose-200 bg-rose-50 p-4 text-sm leading-6 text-rose-950"><strong>Research-only result:</strong> This record is not a diagnosis. Model scores may be uncalibrated, and Grad-CAM does not confirm lesions. Qualified clinician review is required.</div>
    <div className="grid gap-5 xl:grid-cols-[1.05fr_.95fr]">
      <Card className="border-slate-200 shadow-none"><CardHeader className="flex-row items-start justify-between"><div><p className="text-xs font-bold uppercase tracking-wide text-slate-500">Model category</p><CardTitle className="mt-2 text-xl text-navy">{grade ? grade.name : 'Prediction not available'}</CardTitle><p className="mt-2 text-xs text-slate-600">{record.modelName || 'No model data'} {record.modelVersion ? `· ${record.modelVersion}` : ''}</p></div>{grade && <span className={`rounded-pill px-3 py-1.5 text-xs font-bold ${gradeBadgeClass(grade.grade)}`}>Grade {grade.grade}</span>}</CardHeader><CardContent>
        <div className="mb-4 rounded-control border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">{record.predictionPending ? 'This image has been uploaded. A prediction has not been created yet.' : 'Research output · model scores are not diagnostic confidence.'}</div>
        {record.predictionPending && <div className="mb-4"><Button disabled={predictionWorking} onClick={runPrediction}>{predictionWorking ? 'Requesting prediction…' : 'Request prediction'}</Button>{predictionError && <p role="alert" className="mt-2 text-sm text-rose-700">{predictionError}</p>}</div>}
        {!probabilities.length && !record.predictionPending && <p className="rounded-control bg-slate-50 p-4 text-sm text-slate-600">The backend has not returned class probabilities for this record.</p>}
        {probabilities.length > 0 && <div className="h-64 w-full" aria-label="Class score chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={probabilities} layout="vertical" margin={{ top: 3, right: 16, bottom: 0, left: 12 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" domain={[0, 1]} tickFormatter={(value) => `${Math.round(value * 100)}%`} tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="label" width={110} tick={{ fontSize: 11 }} /><Tooltip formatter={(value) => [`${(Number(value) * 100).toFixed(1)}%`, 'Model score']} /><Bar dataKey="score" fill="#0D9488" radius={[0, 5, 5, 0]} /></BarChart></ResponsiveContainer></div>}
        <p className="mt-2 text-[11px] text-slate-500">The model outputs category scores. They are not validated confidence estimates.</p>
        {record.interpretation && <div className="mt-4 space-y-2 rounded-control bg-clinic p-4 text-sm leading-6 text-slate-700"><p className="font-semibold text-navy">{record.interpretation.severity_label}</p><p>{record.interpretation.patient_friendly_explanation}</p><p>{record.interpretation.clinical_summary}</p><p><strong>Suggested next step:</strong> {record.interpretation.recommended_next_step}</p><p><strong>Human review:</strong> {record.interpretation.human_review_required ? 'Required' : 'Not flagged by the backend'}</p></div>}
      </CardContent></Card>
      <div className="space-y-5">
        <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Image & explainability</CardTitle><p className="text-xs leading-5 text-slate-600">Grad-CAM highlights model attention patterns only and does not establish disease.</p></CardHeader><CardContent className="grid gap-3 sm:grid-cols-2"><div><ImagePreview src={original} label={original ? 'Uploaded retinal image' : 'Image unavailable'} alt={record.imageName} onExpand={original ? () => setExpandedImage('original') : undefined} />{original && <a href={original} download={`${record.imageId}-original`} className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-teal hover:underline"><Download size={13} /> Download image</a>}</div><div><ImagePreview src={gradcam} label={gradcam ? 'Grad-CAM · research visualization' : 'Grad-CAM unavailable'} onExpand={gradcam ? () => setExpandedImage('gradcam') : undefined} />{gradcam && <a href={gradcam} download={`${record.id}-gradcam.png`} className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-teal hover:underline"><Download size={13} /> Download visualization</a>}</div></CardContent></Card>
        <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Human review</CardTitle></CardHeader><CardContent>{record.reviewedAt ? <div className="space-y-2 text-sm"><StatusBadge tone="teal">{record.reviewStatus || 'Review recorded'}</StatusBadge><p className="font-semibold text-navy">{record.reviewedGrade === null || record.reviewedGrade === undefined ? 'No doctor-assessed grade returned' : `Doctor-assessed grade ${record.reviewedGrade}`}</p>{patientReview?.patient_visible_summary && <p className="rounded-control bg-clinic p-3 leading-6 text-slate-700"><strong>Doctor-visible summary:</strong> {patientReview.patient_visible_summary}</p>}{patientReview?.doctor_name && <p className="text-xs text-slate-500">Reviewed by {patientReview.doctor_name}</p>}<p className="text-xs text-slate-500">{prettyDate(record.reviewedAt)}</p><p className="text-xs text-slate-500">Private clinical review notes are available to authorized doctors only.</p></div> : <div className="text-sm text-slate-600"><StatusBadge tone="amber">{record.reviewStatus || 'Not reviewed'}</StatusBadge><p className="mt-2">No completed doctor review is recorded for this prediction.</p></div>}</CardContent></Card>
        {user.role === 'PATIENT' && <Link to="/portal/patient/recommendations" state={{ screeningId: record.id }} className="flex h-11 items-center justify-center gap-2 rounded-control bg-teal px-4 text-sm font-semibold text-white hover:bg-teal/90"><Activity size={16} /> Explore educational guidance</Link>}
        {user.role === 'DOCTOR' && <Link to={`/portal/doctor/reviews/${record.id}`} className="flex h-11 items-center justify-center gap-2 rounded-control bg-teal px-4 text-sm font-semibold text-white">Open doctor review</Link>}
      </div>
    </div>
    {expandedImage && <div className="fixed inset-0 z-50 grid place-items-center bg-navy/80 p-5" role="dialog" aria-modal="true" aria-label="Expanded screening visualization" onClick={() => setExpandedImage(null)}><div className="w-full max-w-3xl" onClick={(event) => event.stopPropagation()}><ImagePreview src={expandedImage === 'original' ? original : gradcam} label={expandedImage === 'gradcam' ? 'Grad-CAM visualization' : 'Retinal image'} /><button autoFocus onClick={() => setExpandedImage(null)} className="mt-3 w-full rounded-control bg-white px-4 py-2 text-sm font-semibold text-navy">Close visualization</button></div></div>}
  </PageContainer>
}

export function ScreeningUploadPage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [file, setFile] = useState(null)
  const [eyeSide, setEyeSide] = useState('UNKNOWN')
  const [progress, setProgress] = useState(0)
  const [stageIndex, setStageIndex] = useState(-1)
  const [working, setWorking] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [preview, setPreview] = useState('')
  const stages = ['Upload image', 'Request prediction', 'Request Grad-CAM']

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  const selectFile = (nextFile) => {
    setError('')
    if (!nextFile) return
    if (!['image/jpeg', 'image/png'].includes(nextFile.type)) { setFile(null); setPreview(''); setError('Please select a JPEG or PNG image.'); return }
    if (nextFile.size > 10 * 1024 * 1024) { setFile(null); setPreview(''); setError('The maximum supported file size is 10 MB.'); return }
    setFile(nextFile)
    setPreview(URL.createObjectURL(nextFile))
  }

  const start = async () => {
    if (!file) return
    setConfirming(false)
    setWorking(true)
    setError('')
    try {
      const record = await service.createScreening(user, {
        file,
        eyeSide,
        onProgress: (value) => {
          setProgress(Math.round(value * 0.4))
          setStageIndex(0)
        },
        onPhase: (phase) => {
          const nextStage = phase === 'prediction' ? 1 : 2
          setStageIndex(nextStage)
          setProgress(nextStage === 1 ? 55 : 82)
        },
      })
      setStageIndex(stages.length)
      setProgress(100)
      await queryClient.invalidateQueries({ queryKey: ['screening-history', user.id] })
      await queryClient.invalidateQueries({ queryKey: ['patient-dashboard', user.id] })
      navigate(`/portal/patient/screenings/${record.id}`, { state: { uploadNotice: record.predictionError ? 'The image was saved to your account, but prediction could not be completed. You can retry from this record.' : null } })
    } catch (requestError) {
      setError(requestError.message || 'Upload or screening failed. Please try again.')
      setWorking(false)
    }
  }

  return (
    <PageContainer>
      <PageHeading eyebrow="New retinal image" title="Upload a retinal image" description="Your image is sent to the authenticated FastAPI service. JPEG and PNG files up to 10 MB are accepted." />
      <div className="mb-5 rounded-control border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-950"><strong>Research prototype:</strong> Model output is not a diagnosis and should be reviewed by a qualified eye-care professional.</div>
      <div className="grid gap-5 xl:grid-cols-[1.15fr_.85fr]">
        <Card className="border-slate-200 shadow-none">
          <CardHeader><CardTitle className="text-base text-navy">Retinal image</CardTitle><p className="text-xs text-slate-600">Select an image you are authorized to upload. Remove the file to clear its local preview.</p></CardHeader>
          <CardContent>
            <label onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); selectFile(event.dataTransfer.files?.[0]) }} className="flex min-h-44 cursor-pointer flex-col items-center justify-center rounded-card border-2 border-dashed border-slate-300 bg-slate-50 px-5 py-8 text-center transition hover:border-teal hover:bg-teal-50/40 focus-within:ring-2 focus-within:ring-teal">
              <UploadCloud className="mb-3 text-teal" size={29} /><span className="text-sm font-semibold text-navy">Drop an image here or browse files</span><span className="mt-1 text-xs text-slate-500">JPEG or PNG · max 10 MB</span>
              <input type="file" accept="image/jpeg,image/png" className="sr-only" onChange={(event) => selectFile(event.target.files?.[0])} />
            </label>
            {error && <p role="alert" className="mt-3 rounded-control bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
            {file && <div className="mt-4 flex flex-wrap items-center gap-4 rounded-card border border-slate-200 p-4"><img src={preview} alt="Selected upload preview" className="h-28 w-36 rounded-control bg-slate-100 object-contain" /><div className="min-w-0 flex-1"><p className="break-all text-sm font-semibold text-navy">{file.name}</p><p className="mt-1 text-xs text-slate-600">{(file.size / 1024 / 1024).toFixed(2)} MB · {file.type}</p><button type="button" onClick={() => { setFile(null); setPreview('') }} className="mt-2 text-xs font-semibold text-rose-700 hover:underline">Remove and choose another</button></div></div>}
            <label className="mt-5 block text-sm font-semibold text-slate-700">Eye side<select value={eyeSide} onChange={(event) => setEyeSide(event.target.value)} className="mt-1.5 h-11 w-full rounded-control border border-input bg-white px-3 text-sm"><option value="UNKNOWN">Unknown / not specified</option><option value="LEFT">Left eye</option><option value="RIGHT">Right eye</option></select></label>
            {working && <div className="mt-5 rounded-control bg-slate-50 p-4" aria-live="polite"><div className="mb-3 flex justify-between text-xs font-semibold text-slate-700"><span>Sending request to FastAPI</span><span>{progress}%</span></div><div className="h-2 overflow-hidden rounded-pill bg-slate-200"><div className="h-full rounded-pill bg-teal transition-all" style={{ width: `${progress}%` }} /></div><ol className="mt-3 space-y-2">{stages.map((stage, index) => <li key={stage} className={`flex items-center gap-2 text-xs ${index <= stageIndex ? 'font-semibold text-teal-900' : 'text-slate-500'}`}>{index < stageIndex ? <Check size={14} /> : index === stageIndex ? <LoaderCircle size={14} className="animate-spin" /> : <span className="h-3.5 w-3.5 rounded-full border border-slate-300" />}{stage}</li>)}</ol></div>}
            <Button className="mt-5 w-full" disabled={!file || working} onClick={() => setConfirming(true)}>Continue to confirmation</Button>
          </CardContent>
        </Card>
        <div className="space-y-5">
          <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">What happens next?</CardTitle></CardHeader><CardContent><ol className="space-y-4">{stages.map((stage, index) => <li key={stage} className="flex gap-3"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-teal-50 text-xs font-bold text-teal">{index + 1}</span><span className="pt-1 text-sm text-slate-700">{stage}</span></li>)}</ol></CardContent></Card>
          <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Data handling</CardTitle></CardHeader><CardContent className="text-sm leading-6 text-slate-600">The preview is temporary and is cleared when you leave this page. On confirmation, the actual file is uploaded to the configured backend and linked to the authenticated patient profile.</CardContent></Card>
        </div>
      </div>
      {confirming && <div className="fixed inset-0 z-50 grid place-items-center bg-navy/50 p-5" role="dialog" aria-modal="true" aria-labelledby="upload-confirm-title"><Card className="w-full max-w-lg border-slate-100"><CardHeader><CardTitle id="upload-confirm-title" className="text-xl text-navy">Confirm upload and analysis</CardTitle><p className="text-sm leading-6 text-slate-600">The image will be stored under your authenticated patient profile. The app requests a prediction only after the image upload succeeds.</p></CardHeader><CardContent><div className="rounded-control bg-amber-50 p-3 text-xs leading-5 text-amber-950">Model output is for research use and must not be used alone for a health decision.</div><div className="mt-4 flex justify-end gap-2"><Button variant="outline" onClick={() => setConfirming(false)}>Cancel</Button><Button onClick={start}>Upload and request prediction</Button></div></CardContent></Card></div>}
    </PageContainer>
  )
}
export function ScreeningComparePage() {
  const { user } = useAuth()
  const { data = [], isLoading, isError, error, refetch } = usePortalQuery('screenings-to-compare', (account, signal) => service.getScreenings(account, signal))
  const compatible = data.filter(({ grade, eyeSide }) => grade !== null && eyeSide !== 'UNKNOWN')
  const [firstId, setFirstId] = useState('')
  const [secondId, setSecondId] = useState('')
  const first = compatible.find(({ id }) => id === firstId) || compatible[0]
  const options = compatible.filter((item) => item.eyeSide === first?.eyeSide && item.id !== first?.id)
  const second = options.find(({ id }) => id === secondId) || options[0]
  if (isLoading) return <PageContainer><Loading label="Loading compatible records" /></PageContainer>
  if (isError) return <PageContainer>{errorBlock(error, refetch)}</PageContainer>
  if (compatible.length < 2) return <PageContainer><PageHeading eyebrow="Patient workspace" title="Compare screening records" description="Compare completed model outputs for the same eye." /><StateView title="Two compatible records are needed" message="Your account does not yet have two completed prediction records for the same known eye side." /><Link to="/portal/patient/upload" className="mt-4 inline-flex h-10 items-center gap-2 rounded-control bg-teal px-4 text-sm font-semibold text-white">Upload an image <ArrowRight size={15} /></Link></PageContainer>
  const chartData = compatible.filter((item) => !first || item.eyeSide === first.eyeSide).sort((a, b) => new Date(a.date) - new Date(b.date)).map((item) => ({ date: new Date(item.date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }), grade: item.grade }))
  return <PageContainer><PageHeading eyebrow="Patient workspace" title="Compare screening records" description="Choose records for the same eye. Differences in model grades do not establish progression, improvement, or treatment effect." />
    <div className="mb-5 grid gap-4 md:grid-cols-2"><label className="text-sm font-semibold text-slate-700">Earlier / first record<select value={first?.id || ''} onChange={(event) => { setFirstId(event.target.value); setSecondId('') }} className="mt-1.5 h-11 w-full rounded-control border border-input bg-white px-3">{compatible.map((item) => <option key={item.id} value={item.id}>{new Date(item.date).toLocaleDateString()} · {item.eyeSide} · Grade {item.grade}</option>)}</select></label><label className="text-sm font-semibold text-slate-700">Second record<select value={second?.id || ''} onChange={(event) => setSecondId(event.target.value)} className="mt-1.5 h-11 w-full rounded-control border border-input bg-white px-3">{options.map((item) => <option key={item.id} value={item.id}>{new Date(item.date).toLocaleDateString()} · {item.eyeSide} · Grade {item.grade}</option>)}</select></label></div>
    {!first || !second ? <StateView title="More compatible records are needed" message="Two completed records for the same eye are required for a meaningful side-by-side comparison." /> : <>
      <p className="mb-4 rounded-control bg-clinic p-3 text-sm leading-6 text-slate-700">Recorded model categories: Grade {first.grade} on {new Date(first.date).toLocaleDateString()} and Grade {second.grade} on {new Date(second.date).toLocaleDateString()}. This summary describes stored outputs only and does not imply progression or improvement.</p>
      <div className="mb-5 grid gap-4 lg:grid-cols-2">{[first, second].map((item) => <Card key={item.id} className="border-slate-200 shadow-none"><CardHeader className="flex-row items-center justify-between"><div><CardTitle className="text-base text-navy">{new Date(item.date).toLocaleDateString()}</CardTitle><p className="mt-1 text-xs text-slate-500">{item.eyeSide} eye · {item.id}</p></div><span className={`rounded-pill px-3 py-1.5 text-xs font-bold ${gradeBadgeClass(item.grade)}`}>Grade {item.grade} · {gradeFor(item.grade)?.short}</span></CardHeader><CardContent><ComparisonImage record={item} /></CardContent></Card>)}</div>
      <Card className="mb-5 border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Model score comparison</CardTitle><p className="text-xs text-slate-600">Estimated category scores from separate records. They are uncalibrated.</p></CardHeader><CardContent className="grid gap-7 md:grid-cols-2">{[first, second].map((item) => <div key={item.id} className="h-56"><p className="mb-2 text-xs font-semibold text-slate-600">{new Date(item.date).toLocaleDateString()}</p><ResponsiveContainer width="100%" height="100%"><BarChart data={probabilityEntries(item.probabilities)} layout="vertical" margin={{ left: 5, right: 10 }}><XAxis type="number" domain={[0, 1]} hide /><YAxis type="category" dataKey="label" width={100} tick={{ fontSize: 10 }} /><Tooltip formatter={(value) => [`${(Number(value) * 100).toFixed(1)}%`, 'Model score']} /><Bar dataKey="score" fill="#087e8b" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>)}</CardContent></Card>
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Recorded grade timeline</CardTitle></CardHeader><CardContent><div className="h-60"><ResponsiveContainer width="100%" height="100%"><LineChart data={chartData}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" /><YAxis domain={[0, 4]} ticks={[0, 1, 2, 3, 4]} /><Tooltip /><Line dataKey="grade" stroke="#087e8b" strokeWidth={2} /></LineChart></ResponsiveContainer></div><p className="mt-2 text-xs leading-5 text-amber-900">The timeline reflects recorded model categories only. It cannot establish disease progression, improvement, or treatment effectiveness.</p></CardContent></Card>
    </>}
  </PageContainer>
}

export function PatientProfilePage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const { data: profile, isLoading, isError, error, refetch } = usePortalQuery('patient-profile', (account, signal) => service.getProfile(account, signal))
  const schema = z.object({ dateOfBirth: z.string().optional(), gender: z.enum(['MALE', 'FEMALE', 'OTHER', 'PREFER_NOT_TO_SAY']) })
  const form = useForm({ resolver: zodResolver(schema, undefined, { mode: 'sync' }), values: profile ? { dateOfBirth: profile.dateOfBirth || '', gender: profile.gender || 'PREFER_NOT_TO_SAY' } : undefined })
  const [saved, setSaved] = useState(false)
  const [errorText, setErrorText] = useState('')
  if (isLoading) return <PageContainer><Loading label="Loading account profile" /></PageContainer>
  if (isError) return <PageContainer>{errorBlock(error, refetch)}</PageContainer>
  const submit = form.handleSubmit(async (values) => {
    setSaved(false); setErrorText('')
    try {
      const updated = await service.updateProfile(user, values)
      queryClient.setQueryData(['patient-profile', user.id], updated)
      setSaved(true)
    } catch (requestError) { setErrorText(requestError.message) }
  })
  const fieldClass = 'mt-1.5 h-11 w-full rounded-control border border-input bg-white px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring'
  return <PageContainer><PageHeading eyebrow="Patient workspace" title="Profile" description="Your account identity comes from authentication. The current patient profile API supports date of birth and gender." />
    <div className="grid gap-5 xl:grid-cols-[1.2fr_.8fr]">
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Personal information</CardTitle></CardHeader><CardContent><form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm font-medium text-slate-700">Full name<input value={profile.fullName || ''} readOnly className={`${fieldClass} bg-slate-50 text-slate-600`} /></label>
        <label className="text-sm font-medium text-slate-700">Email<input value={profile.email || ''} disabled className={`${fieldClass} bg-slate-50 text-slate-500`} /></label>
        <label className="text-sm font-medium text-slate-700">Date of birth<input type="date" max={new Date().toISOString().slice(0, 10)} {...form.register('dateOfBirth')} className={fieldClass} /></label>
        <label className="text-sm font-medium text-slate-700">Gender<select {...form.register('gender')} className={fieldClass}><option value="PREFER_NOT_TO_SAY">Prefer not to say</option><option value="FEMALE">Female</option><option value="MALE">Male</option><option value="OTHER">Other</option></select></label>
        <label className="text-sm font-medium text-slate-700">Patient code<input value={profile.patientCode || 'Not assigned'} disabled className={`${fieldClass} bg-slate-50 text-slate-500`} /></label>
        {errorText && <p role="alert" className="sm:col-span-2 text-sm text-rose-700">{errorText}</p>}{saved && <p role="status" className="sm:col-span-2 text-sm font-semibold text-emerald-800">Profile saved.</p>}
        <div className="sm:col-span-2"><Button type="submit" disabled={form.formState.isSubmitting}>{form.formState.isSubmitting ? 'Saving…' : 'Save profile'}</Button></div>
      </form></CardContent></Card>
      <div className="space-y-5"><Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Profile API coverage</CardTitle></CardHeader><CardContent><p className="text-sm leading-6 text-slate-600">Phone number, diabetes history and editable name fields are not part of the current backend profile schema, so they are not collected or stored here.</p><p className="mt-3 text-sm text-slate-600">Password recovery and password change endpoints are also unavailable. Contact your system administrator for account support.</p></CardContent></Card><Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Session security</CardTitle></CardHeader><CardContent className="space-y-2 text-sm leading-6 text-slate-700"><p>Passwords are sent only to the authentication endpoint and are never persisted by the frontend.</p><p>The current JWT remains in sessionStorage until sign out or expiry. The backend does not provide HttpOnly cookie authentication.</p></CardContent></Card></div>
    </div>
  </PageContainer>
}

function FeatureUnavailable({ title, capability }) {
  const { user } = useAuth()
  const returnPath = `/portal/${user?.role?.toLowerCase() || 'patient'}`
  return <PageContainer>
    <PageHeading eyebrow="Backend capability" title={title} description={"The current FastAPI backend does not expose " + capability + "."} />
    <Card className="max-w-3xl border-slate-200 shadow-none"><CardContent className="flex gap-4 p-5 sm:p-6">
      <span className="grid h-11 w-11 shrink-0 place-items-center rounded-card bg-clinic text-navy"><ShieldCheck size={20} /></span>
      <div><h2 className="font-semibold text-navy">No information is being fabricated</h2><p className="mt-2 text-sm leading-6 text-slate-600">This feature will remain unavailable until the backend provides the required authenticated endpoint and ownership or role checks.</p><Link to={returnPath} className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-teal"><ArrowLeft size={15} /> Return to your overview</Link></div>
    </CardContent></Card>
  </PageContainer>
}

export function RecommendationsPage() { return <FeatureUnavailable title="Care education" capability="recommendation content and source retrieval" /> }
export function NotificationsPage() { return <FeatureUnavailable title="Notifications" capability="a patient-specific notification feed" /> }
export function ReportsPage() {
  const { user } = useAuth()
  const query = usePortalQuery('patient-reports', (account, signal) => service.getReports(account, signal), { enabled: user?.role === 'PATIENT' })
  if (user?.role !== 'PATIENT') return <FeatureUnavailable title="Reports" capability="a doctor-authorized report access policy" />
  if (query.isLoading) return <PageContainer><Loading label="Loading reports" /></PageContainer>
  if (query.isError) return <PageContainer>{errorBlock(query.error, query.refetch)}</PageContainer>
  return <PageContainer><PageHeading eyebrow="Patient workspace" title="Reports" description="Reports generated from saved screening predictions in your account." />
    {query.data.length === 0 ? <StateView title="No reports yet" message="Generate a report from a completed screening record. Reports will appear here after the backend confirms generation." /> : <div className="space-y-3">{query.data.map((report) => {
      const version = report.versions?.slice().sort((a, b) => b.version_number - a.version_number)[0]
      const result = version?.structured_findings?.ai_screening_result
      const grade = gradeFor(result?.predicted_grade)
      return <Card key={report.id} className="border-slate-200 shadow-none"><CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"><div><h2 className="font-semibold text-navy">{report.title}</h2><p className="mt-1 text-xs text-slate-600">Generated {prettyDate(report.created_at)}{grade ? ` · Grade ${grade.grade} · ${grade.short}` : ''} · {report.status}</p></div><Link className="inline-flex h-9 items-center justify-center rounded-control bg-teal px-3 text-xs font-semibold text-white" to={`/portal/patient/reports/${report.id}`}>Open report <ArrowRight size={14} /></Link></CardContent></Card>
    })}</div>}
  </PageContainer>
}

export function ReportPreviewPage() {
  const { screeningId: reportId } = useParams()
  const { user } = useAuth()
  const query = useQuery({ queryKey: ['patient-report', user?.id, reportId], queryFn: ({ signal }) => service.getReport(user, reportId, signal), enabled: Boolean(user && reportId && user.role === 'PATIENT') })
  const [downloadError, setDownloadError] = useState('')
  const [downloading, setDownloading] = useState(false)
  if (user?.role !== 'PATIENT') return <FeatureUnavailable title="Report preview" capability="a doctor-authorized report access policy" />
  if (query.isLoading) return <PageContainer><Loading label="Loading report" /></PageContainer>
  if (query.isError) return <PageContainer>{errorBlock(query.error, query.refetch)}</PageContainer>
  const report = query.data
  const version = report.versions?.slice().sort((a, b) => b.version_number - a.version_number)[0]
  const findings = version?.structured_findings || {}
  const screening = findings.ai_screening_result || {}
  const patientView = findings.patient_friendly_interpretation || {}
  const grade = gradeFor(screening.predicted_grade)
  const reportScores = probabilityEntries(screening.class_scores)
  const patientDetails = findings.patient_details || {}
  const predictedScore = screening.predicted_class_model_score ?? reportScores.find((item) => item.grade === grade?.grade)?.score
  const scoreAboveThreshold = screening.score_above_threshold ?? (predictedScore != null && predictedScore > 0.75)
  const referencesStatus = findings.supporting_references_status || 'UNKNOWN'
  const download = async () => {
    setDownloading(true); setDownloadError('')
    try {
      const blob = await service.downloadReport(user, report.id)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = `retinacare-report-${report.id}.pdf`; document.body.appendChild(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) { setDownloadError(error.message) } finally { setDownloading(false) }
  }
  const sources = version?.cited_sources || []
  return <PageContainer><PageHeading eyebrow="Patient report" title={report.title} description={`Generated ${prettyDate(report.created_at)} · ${report.status}`} action={<div className="flex flex-wrap gap-2"><Button variant="outline" onClick={() => window.print()}><Printer size={15} />Print report</Button><Button variant="outline" disabled={downloading || !version?.pdf_available} onClick={download}><Download size={15} />{downloading ? 'Preparing PDF…' : 'Download PDF'}</Button></div>} />
    {downloadError && <p role="alert" className="mb-4 text-sm text-rose-700">{downloadError}</p>}
    <div className="mb-5 rounded-control border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-950">Research-only screening information. This report is not a diagnosis or prescription. Discuss results with a qualified eye-care professional.</div>
    <Card className="mb-5 border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Patient details</CardTitle></CardHeader><CardContent className="grid gap-3 text-sm sm:grid-cols-2"><p><strong>Full name:</strong> {patientDetails.full_name || 'Not recorded'}</p><p><strong>Patient reference:</strong> {patientDetails.patient_reference || findings.patient_reference || 'Not recorded'}</p><p><strong>Date of birth:</strong> {patientDetails.date_of_birth || 'Not recorded'}</p><p><strong>Gender:</strong> {patientDetails.gender || 'Not recorded'}</p></CardContent></Card>
    <div className="grid gap-5 lg:grid-cols-2">
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Screening result</CardTitle></CardHeader><CardContent className="space-y-3 text-sm text-slate-700"><p><strong>Category:</strong> {grade ? `Grade ${grade.grade} · ${grade.name}` : 'Not returned'}</p><p><strong>Eye:</strong> {findings.eye_side || 'Unknown'}</p><p><strong>Prediction ID:</strong> <span className="break-all">{findings.prediction_id || report.prediction_id}</span></p><p><strong>Model:</strong> {findings.model_name || 'Not returned'} {findings.model_version || ''}</p><p><strong>Doctor review:</strong> {patientView.doctor_review_status || 'Status unavailable'}{patientView.doctor_review_required ? ' · required' : ''}</p><p><strong>Summary:</strong> {patientView.screening_summary || 'Not included in this report version.'}</p>{reportScores.length > 0 && <div className="border-t border-slate-100 pt-3"><p className="mb-2 font-semibold text-navy">Original model scores · not clinical confidence</p><ul className="space-y-1">{reportScores.map((item) => <li key={item.grade} className="flex justify-between gap-3"><span>Grade {item.grade} · {item.label}</span><span>{(item.score * 100).toFixed(1)}%</span></li>)}</ul></div>}</CardContent></Card>
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Patient-friendly explanation</CardTitle></CardHeader><CardContent className="space-y-3 text-sm leading-6 text-slate-700"><p>{patientView.explanation || patientView.what_result_may_mean || 'No explanation was returned in this report version.'}</p><div className="rounded-control bg-clinic p-3"><strong>Next step:</strong> {patientView.recommended_next_step || 'Consult a qualified eye-care professional.'}</div></CardContent></Card>
      <Card className="border-slate-200 shadow-none lg:col-span-2"><CardHeader><CardTitle className="text-base text-navy">Educational information and references</CardTitle><p className="text-xs text-slate-500">Approved RAG source status: {referencesStatus.replaceAll('_', ' ').toLowerCase()}</p></CardHeader><CardContent className="space-y-4">{findings.educational_information?.length ? findings.educational_information.map((item, index) => <p key={`${index}-${item.text}`} className="text-sm leading-6 text-slate-700">{item.text}</p>) : <p className="text-sm text-slate-600">No source-backed Gemini education was returned for this report. No content was added by the frontend.</p>}{sources.length > 0 && <div><h3 className="mb-2 text-sm font-semibold text-navy">Retrieved references</h3><ul className="list-inside list-disc space-y-2 text-sm text-slate-700">{sources.map((source, index) => <li key={source.chunk_id || index}>{source.document_title || 'Reference'}{source.publisher ? ` · ${source.publisher}` : ''}{source.publication_date ? ` · ${source.publication_date}` : ''}{source.source_url && <> · <a className="text-teal underline" href={source.source_url} target="_blank" rel="noreferrer">Source</a></>}</li>)}</ul></div>}</CardContent></Card>
    </div>
    {predictedScore != null && <Card className="mt-5 border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Model score and review</CardTitle></CardHeader><CardContent className="space-y-2 text-sm leading-6 text-slate-700"><p><strong>Predicted-class model score:</strong> {(Number(predictedScore) * 100).toFixed(1)}% · {scoreAboveThreshold ? 'above' : 'at or below'} the 75% display threshold.</p><p>This per-image model score is not dataset accuracy or a clinically validated confidence measure. Qualified clinician review is required for every result.</p>{!scoreAboveThreshold && <p className="font-medium text-amber-900">The score is below the display threshold. Please discuss this screening with a qualified eye-care professional. The AI does not issue prescriptions.</p>}</CardContent></Card>}
    <Link to="/portal/patient/reports" className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-teal"><ArrowLeft size={15} /> Back to reports</Link>
  </PageContainer>
}
export function PatientSettingsPage() { return <FeatureUnavailable title="Account settings" capability="password change and account preference APIs" /> }
export function DoctorReviewQueuePage() {
  const { user } = useAuth()
  const [filters, setFilters] = useState({ review_status: 'UNREVIEWED', grade: '', priority: '', date_from: '', date_to: '', skip: 0, limit: 25 })
  const query = useQuery({ queryKey: ['doctor-review-queue', user?.id, filters], queryFn: ({ signal }) => service.getReviews(user, Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== '')), signal), enabled: user?.role === 'DOCTOR' })
  const setFilter = (key, value) => setFilters((current) => ({ ...current, [key]: value, skip: 0 }))
  if (query.isLoading) return <PageContainer><Loading label="Loading assigned screening reviews" /></PageContainer>
  if (query.isError) return <PageContainer>{errorBlock(query.error, query.refetch)}</PageContainer>
  const records = query.data.records || []
  const input = 'mt-1 h-10 w-full rounded-control border border-input bg-white px-3 text-sm'
  return <PageContainer><PageHeading eyebrow="Doctor workspace" title="Review queue" description="Only patient records explicitly assigned to your doctor account are listed. Review priority is a workflow label derived from the model grade, not a clinical urgency estimate." />
    <Card className="mb-5 border-slate-200 shadow-none"><CardContent className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
      <label className="text-xs font-semibold text-slate-600">Review status<select className={input} value={filters.review_status} onChange={(event) => setFilter('review_status', event.target.value)}><option value="">All statuses</option><option value="UNREVIEWED">Pending review</option><option value="IN_REVIEW">In review</option><option value="REVIEWED">Reviewed</option></select></label>
      <label className="text-xs font-semibold text-slate-600">DR grade<select className={input} value={filters.grade} onChange={(event) => setFilter('grade', event.target.value)}><option value="">All grades</option>{DR_GRADES.map(({ grade, short }) => <option key={grade} value={grade}>Grade {grade} · {short}</option>)}</select></label>
      <label className="text-xs font-semibold text-slate-600">Review priority<select className={input} value={filters.priority} onChange={(event) => setFilter('priority', event.target.value)}><option value="">All priorities</option>{['ROUTINE', 'LOW', 'MODERATE', 'HIGH', 'URGENT'].map((item) => <option key={item}>{item}</option>)}</select></label>
      <label className="text-xs font-semibold text-slate-600">From date<input type="date" className={input} value={filters.date_from} onChange={(event) => setFilter('date_from', event.target.value)} /></label>
      <label className="text-xs font-semibold text-slate-600">To date<input type="date" className={input} value={filters.date_to} onChange={(event) => setFilter('date_to', event.target.value)} /></label>
    </CardContent></Card>
    {records.length === 0 ? <StateView title="No assigned screenings match these filters" message="The queue uses real completed or failed prediction records for patients assigned to your account. An administrator manages doctor access grants." /> : <Card className="border-slate-200 shadow-none"><CardContent className="overflow-x-auto p-0"><table className="w-full min-w-[900px] text-left text-sm"><thead className="border-b border-slate-200 text-xs text-slate-500"><tr>{['Patient reference', 'Screening ID', 'Date', 'Eye', 'AI grade', 'Severity', 'Priority', 'Review', 'Report'].map((item) => <th key={item} className="px-4 py-3">{item}</th>)}<th className="px-4 py-3">Open</th></tr></thead><tbody className="divide-y divide-slate-100">{records.map((record) => { const grade = gradeFor(record.ai_predicted_grade); return <tr key={record.prediction_id}><td className="px-4 py-3 font-semibold text-navy">{record.patient_reference}</td><td className="px-4 py-3 font-mono text-xs">{record.prediction_id.slice(-12)}</td><td className="px-4 py-3">{new Date(record.screening_date).toLocaleDateString()}</td><td className="px-4 py-3">{record.eye_side}</td><td className="px-4 py-3">{grade ? `Grade ${grade.grade} · ${grade.short}` : 'Unclassified'}</td><td className="px-4 py-3">{record.severity_label}</td><td className="px-4 py-3">{record.review_priority}</td><td className="px-4 py-3"><StatusBadge tone={record.review_status === 'REVIEWED' ? 'green' : 'amber'}>{record.review_status}</StatusBadge></td><td className="px-4 py-3">{record.report_status || 'No report'}</td><td className="px-4 py-3"><Link className="font-semibold text-teal hover:underline" to={`/portal/doctor/reviews/${record.prediction_id}`}>Review</Link></td></tr> })}</tbody></table></CardContent><div className="flex items-center justify-between border-t border-slate-100 p-4 text-xs text-slate-500"><span>{query.data.total} assigned record{query.data.total === 1 ? '' : 's'}</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={filters.skip === 0} onClick={() => setFilters((value) => ({ ...value, skip: Math.max(0, value.skip - value.limit) }))}>Previous</Button><Button size="sm" variant="outline" disabled={filters.skip + records.length >= query.data.total} onClick={() => setFilters((value) => ({ ...value, skip: value.skip + value.limit }))}>Next</Button></div></div></Card>}
  </PageContainer>
}

export function DoctorReviewPage() {
  const { screeningId } = useParams()
  const { user } = useAuth()
  const client = useQueryClient()
  const query = useQuery({ queryKey: ['doctor-screening', user?.id, screeningId], queryFn: ({ signal }) => service.getDoctorReviewDetail(user, screeningId, signal), enabled: Boolean(user && screeningId && user.role === 'DOCTOR') })
  const [status, setStatus] = useState('REVIEWED')
  const [grade, setGrade] = useState('')
  const [notes, setNotes] = useState('')
  const [visibleSummary, setVisibleSummary] = useState('')
  const [plan, setPlan] = useState({ assessment_summary: '', follow_up_recommendation: '', general_care_instructions: '', follow_up_date: '' })
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const record = query.data
  const sourceImage = usePrivateImage(record?.image_url)
  const gradcam = usePrivateImage(record?.gradcam_url)
  const saveReview = async (event) => {
    event.preventDefault(); setError(''); setWorking(true)
    try {
      await service.submitDoctorReview(user, screeningId, { review_status: status, doctor_assessed_grade: grade === '' ? null : Number(grade), review_notes: notes, patient_visible_summary: visibleSummary || null })
      setNotes(''); setVisibleSummary('')
      await Promise.all([client.invalidateQueries({ queryKey: ['doctor-screening', user.id, screeningId] }), client.invalidateQueries({ queryKey: ['doctor-review-queue', user.id] })])
    } catch (requestError) { setError(requestError.message) } finally { setWorking(false) }
  }
  const savePlan = async (event) => {
    event.preventDefault(); setError(''); setWorking(true)
    try {
      await service.createCarePlan(user, screeningId, { ...plan, follow_up_date: plan.follow_up_date || null })
      setPlan({ assessment_summary: '', follow_up_recommendation: '', general_care_instructions: '', follow_up_date: '' })
      await Promise.all([client.invalidateQueries({ queryKey: ['doctor-screening', user.id, screeningId] }), client.invalidateQueries({ queryKey: ['doctor-review-queue', user.id] }), client.invalidateQueries({ queryKey: ['patient-care-plans'] })])
    } catch (requestError) { setError(requestError.message) } finally { setWorking(false) }
  }
  if (user?.role !== 'DOCTOR') return <FeatureUnavailable title="Doctor review" capability="doctor authorization" />
  if (query.isLoading) return <PageContainer><Loading label="Loading authorized screening" /></PageContainer>
  if (query.isError) return <PageContainer>{errorBlock(query.error, query.refetch)}</PageContainer>
  const aiGrade = gradeFor(record.predicted_grade)
  const scores = probabilityEntries(record.class_probabilities)
  const field = 'mt-1 w-full rounded-control border border-input bg-white px-3 py-2.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-teal'
  const report = record.report?.structured_findings || null
  const reportInterpretation = report?.patient_friendly_interpretation || {}
  return <PageContainer><Link to="/portal/doctor/reviews" className="mb-5 inline-flex items-center gap-2 text-sm font-semibold text-teal"><ArrowLeft size={15} /> Back to queue</Link><PageHeading eyebrow="Authorized clinical review" title={`Screening · ${record.patient_reference}`} description={`${new Date(record.screening_date).toLocaleString()} · ${record.eye_side} eye · ID ${record.prediction_id}`} />
    <div className="mb-5 rounded-control border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-950">Research screening result. AI grade and scores are preserved as generated; they are not a diagnosis. Grad-CAM is an attention visualization and does not confirm lesions.</div>
    <div className="grid gap-5 xl:grid-cols-2">
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">AI-generated screening data</CardTitle><p className="text-xs text-slate-500">{record.model_name} · {record.model_version} · {record.status}</p></CardHeader><CardContent><p className="font-semibold text-navy">{aiGrade ? `Grade ${aiGrade.grade} · ${aiGrade.name}` : 'Unclassified model output'}</p><div className="mt-3 space-y-2">{scores.length ? scores.map((score) => <div key={score.grade} className="flex justify-between rounded-control bg-slate-50 px-3 py-2 text-sm"><span>Grade {score.grade} · {score.label}</span><span>{(score.score * 100).toFixed(1)}% model score</span></div>) : <p className="text-sm text-slate-600">No class scores were returned.</p>}</div><div className="mt-4 space-y-2 rounded-control bg-clinic p-4 text-sm leading-6 text-slate-700"><strong>{record.interpretation.severity_label}</strong><p>{record.interpretation.patient_friendly_explanation}</p><p>{record.interpretation.clinical_summary}</p><p><strong>Next step:</strong> {record.interpretation.recommended_next_step}</p><p><strong>Workflow priority:</strong> {record.interpretation.review_priority}</p></div></CardContent></Card>
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Retinal images</CardTitle></CardHeader><CardContent className="grid gap-4 sm:grid-cols-2"><div><p className="mb-2 text-xs font-semibold text-slate-600">Original image · {record.image_filename}</p><ImagePreview src={sourceImage} alt="Original retinal screening image" label={sourceImage ? 'Original retinal image' : 'Original image unavailable'} /></div><div><p className="mb-2 text-xs font-semibold text-slate-600">Grad-CAM · attention only</p><ImagePreview src={gradcam} alt="Grad-CAM attention visualization" label={gradcam ? 'Grad-CAM visualization' : 'Grad-CAM unavailable'} /></div></CardContent></Card>
    </div>
    <div className="mt-5 grid gap-5 xl:grid-cols-2">
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Doctor review</CardTitle><p className="text-xs text-slate-600">Your entry is recorded with your account identity and timestamp. Prior review events remain in the history.</p></CardHeader><CardContent><form onSubmit={saveReview} className="space-y-3"><label className="block text-sm font-medium text-slate-700">Review status<select className={field} value={status} onChange={(event) => setStatus(event.target.value)}><option value="IN_REVIEW">In review</option><option value="REVIEWED">Reviewed</option></select></label><label className="block text-sm font-medium text-slate-700">Doctor-assessed grade (separate from AI)<select className={field} value={grade} onChange={(event) => setGrade(event.target.value)}><option value="">Not recorded</option>{DR_GRADES.map(({ grade: value, short }) => <option key={value} value={value}>Grade {value} · {short}</option>)}</select></label><label className="block text-sm font-medium text-slate-700">Private clinical review notes<textarea className={field} rows={4} value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={10000} placeholder={status === 'REVIEWED' ? 'Required to complete the review' : 'Optional while review is in progress'} /></label><label className="block text-sm font-medium text-slate-700">Patient-visible review summary (optional)<textarea className={field} rows={3} value={visibleSummary} onChange={(event) => setVisibleSummary(event.target.value)} maxLength={5000} placeholder="Only this separate summary is returned to the patient" /></label><p className="text-xs leading-5 text-slate-500">Private notes are restricted to authorized doctors. Patients receive only the explicit patient-visible summary.</p>{error && <p role="alert" className="text-sm text-rose-700">{error}</p>}<Button disabled={working}>{working ? 'Saving review…' : 'Save review event'}</Button></form></CardContent></Card>
      <Card className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Doctor-approved care plan</CardTitle><p className="text-xs leading-5 text-slate-600">This creates a doctor-authored follow-up plan, not a prescription. Do not enter medication orders or doses here.</p></CardHeader><CardContent><form onSubmit={savePlan} className="space-y-3">{[['assessment_summary', 'Assessment summary'], ['follow_up_recommendation', 'Follow-up recommendation'], ['general_care_instructions', 'General care instructions']].map(([key, label]) => <label key={key} className="block text-sm font-medium text-slate-700">{label}<textarea required className={field} rows={3} maxLength={10000} value={plan[key]} onChange={(event) => setPlan((value) => ({ ...value, [key]: event.target.value }))} /></label>)}<label className="block text-sm font-medium text-slate-700">Follow-up date (optional)<input type="date" className={field} value={plan.follow_up_date} onChange={(event) => setPlan((value) => ({ ...value, follow_up_date: event.target.value }))} /></label><Button variant="outline" disabled={working}>{working ? 'Saving care plan…' : 'Approve and share care plan'}</Button></form></CardContent></Card>
    </div>
    <Card className="mt-5 border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Review history</CardTitle></CardHeader><CardContent>{record.review_history.length ? <div className="space-y-3">{record.review_history.map((item) => <div key={item.id} className="rounded-control border border-slate-100 p-4"><div className="flex flex-wrap justify-between gap-2 text-sm"><strong className="text-navy">{item.doctor_name} · {item.review_status}{item.doctor_assessed_grade !== null ? ` · Doctor grade ${item.doctor_assessed_grade}` : ''}</strong><span className="text-xs text-slate-500">{new Date(item.created_at).toLocaleString()}</span></div>{item.review_notes && <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-700">{item.review_notes}</p>}{item.patient_visible_summary && <p className="mt-2 rounded-control bg-clinic p-3 text-sm leading-6 text-slate-700"><strong>Patient-visible summary:</strong> {item.patient_visible_summary}</p>}</div>)}</div> : <p className="text-sm text-slate-600">No doctor review events have been recorded for this screening.</p>}</CardContent></Card>
    {record.care_plans.length > 0 && <Card className="mt-5 border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Existing care plans</CardTitle></CardHeader><CardContent className="space-y-3">{record.care_plans.map((item) => <div key={item.id} className="rounded-control bg-clinic p-4 text-sm leading-6 text-slate-700"><p><strong>{item.doctor_name} · Approved {new Date(item.approved_at).toLocaleString()}</strong></p><p className="mt-2"><strong>Assessment:</strong> {item.assessment_summary}</p><p><strong>Follow-up:</strong> {item.follow_up_recommendation}</p><p><strong>General instructions:</strong> {item.general_care_instructions}</p>{item.follow_up_date && <p><strong>Follow-up date:</strong> {item.follow_up_date}</p>}</div>)}</CardContent></Card>}
    {record.report && <Card className="mt-5 border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Backend-generated report</CardTitle><p className="text-xs text-slate-500">{record.report.title} · {record.report.status} · Version {record.report.version_number || 'unavailable'}</p></CardHeader><CardContent className="space-y-3 text-sm leading-6 text-slate-700"><p>{reportInterpretation.explanation || 'No patient-friendly explanation is present in this report.'}</p><p>{reportInterpretation.screening_summary || ''}</p><p><strong>Recommended next step:</strong> {reportInterpretation.recommended_next_step || 'Not included'}</p><p className="text-xs">This Gemini-generated educational report remains separate from this doctor review and care plan.</p></CardContent></Card>}
  </PageContainer>
}

export function PatientTreatmentPlansPage() {
  const query = usePortalQuery('patient-care-plans', (user, signal) => service.getPatientCarePlans(user, signal))
  if (query.isLoading) return <PageContainer><Loading label="Loading doctor-approved care plans" /></PageContainer>
  if (query.isError) return <PageContainer>{errorBlock(query.error, query.refetch)}</PageContainer>
  return <PageContainer><PageHeading eyebrow="Patient workspace" title="Doctor-approved care plans" description="These plans are authored and approved by a doctor. They are separate from AI-generated education and screening results." />
    {query.data.length === 0 ? <StateView title="No approved care plans" message="Doctor-approved plans appear here after your doctor adds one to an authorized screening. Private doctor review notes are not shown." /> : <div className="space-y-4">{query.data.map((plan) => <Card key={plan.id} className="border-slate-200 shadow-none"><CardHeader><CardTitle className="text-base text-navy">Care plan · {plan.patient_reference}</CardTitle><p className="text-xs text-slate-500">Approved by {plan.doctor_name} · {new Date(plan.approved_at).toLocaleString()}</p></CardHeader><CardContent className="space-y-3 text-sm leading-6 text-slate-700"><p><strong>Assessment:</strong> {plan.assessment_summary}</p><p><strong>Follow-up:</strong> {plan.follow_up_recommendation}</p><p><strong>General care instructions:</strong> {plan.general_care_instructions}</p>{plan.follow_up_date && <p><strong>Follow-up date:</strong> {new Date(`${plan.follow_up_date}T00:00:00`).toLocaleDateString()}</p>}<Link className="text-xs font-semibold text-teal hover:underline" to={`/portal/patient/screenings/${plan.prediction_id}`}>View related screening</Link><p className="text-xs text-slate-500">This plan is not an e-prescription. No medication or dose orders are issued here.</p></CardContent></Card>)}</div>}
  </PageContainer>
}

export function DoctorTreatmentPage() { return <FeatureUnavailable title="Prescription workflow" capability="a separate prescription system with explicit doctor authorization and medication safety requirements" /> }
