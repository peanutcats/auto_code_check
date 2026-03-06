import {
  SettingOutlined,
  CheckCircleOutlined,
  CloudUploadOutlined,
  DeleteOutlined,
  DownloadOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  FileSearchOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  RobotOutlined,
} from '@ant-design/icons';
import {
  Alert,
  App as AntApp,
  Button,
  Card,
  Col,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  Layout,
  List,
  message,
  Modal,
  Progress,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Tooltip,
  Typography,
  Upload,
} from 'antd';
import type { UploadFile } from 'antd/es/upload/interface';
import { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import type {
  AssignmentDetail,
  AssignmentListItem,
  LLMConfigPayload,
  LLMStatus,
  LLMTestResult,
  ProgressResponse,
  ResultDetail,
  ResultSummary,
} from './types';

const { Header, Content } = Layout;
const { Paragraph, Text } = Typography;

const initialProgress: ProgressResponse = {
  assignment_id: 0,
  total_count: 0,
  pending_count: 0,
  processing_count: 0,
  success_count: 0,
  failed_count: 0,
  status: 'idle',
  latest_message: '',
};

const STATUS_MAP: Record<string, { color: string; label: string }> = {
  draft: { color: 'default', label: '草稿' },
  active: { color: 'blue', label: '已启用' },
  grading: { color: 'processing', label: '批阅中' },
  completed: { color: 'green', label: '已完成' },
};

const TASK_STATUS_MAP: Record<string, { color: string; label: string }> = {
  pending: { color: 'gold', label: '等待中' },
  processing: { color: 'blue', label: '处理中' },
  success: { color: 'green', label: '已完成' },
  failed: { color: 'red', label: '失败' },
};

function AppBody() {
  const [form] = Form.useForm();
  const [assignmentFiles, setAssignmentFiles] = useState<UploadFile[]>([]);
  const [submissionFiles, setSubmissionFiles] = useState<UploadFile[]>([]);
  const [assignments, setAssignments] = useState<AssignmentListItem[]>([]);
  const [selectedId, setSelectedId] = useState<number>();
  const [selectedAssignment, setSelectedAssignment] = useState<AssignmentDetail>();
  const [llmStatus, setLlmStatus] = useState<LLMStatus>();
  const [progress, setProgress] = useState<ProgressResponse>(initialProgress);
  const [results, setResults] = useState<ResultSummary[]>([]);
  const [detail, setDetail] = useState<ResultDetail>();
  const [detailOpen, setDetailOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [grading, setGrading] = useState(false);
  const [messageApi, contextHolder] = message.useMessage();
  const { modal } = AntApp.useApp();
  const [editAssignmentOpen, setEditAssignmentOpen] = useState(false);
  const [editForm] = Form.useForm();
  const [editingResult, setEditingResult] = useState(false);
  const [resultForm] = Form.useForm();
  const [llmConfigOpen, setLlmConfigOpen] = useState(false);
  const [llmConfigSaving, setLlmConfigSaving] = useState(false);
  const [llmTesting, setLlmTesting] = useState(false);
  const [llmTestResult, setLlmTestResult] = useState<LLMTestResult>();
  const [llmForm] = Form.useForm();
  const currentProvider = Form.useWatch('provider', llmForm) ?? llmStatus?.provider ?? 'mock';

  const completionPercent = useMemo(() => {
    if (!progress.total_count) return 0;
    return Math.round(
      ((progress.success_count + progress.failed_count) / progress.total_count) * 100
    );
  }, [progress]);

  /* ---------- Data fetching ---------- */
  const refreshAssignments = async () => {
    const list = await api.listAssignments();
    setAssignments(list);
    if (!selectedId && list[0]) {
      setSelectedId(list[0].id);
    }
  };

  const refreshLLMStatus = async () => {
    const status = await api.getLLMStatus();
    setLlmStatus(status);
    return status;
  };

  const fillLLMForm = (status: LLMStatus) => {
    llmForm.setFieldsValue({
      provider: status.provider,
      base_url: status.base_url,
      api_key: '',
      clear_api_key: false,
      api_path: status.api_path || '/chat/completions',
      model_name: status.provider === 'mock' ? '' : status.model_name,
      timeout_seconds: status.timeout_seconds ?? 30,
      temperature: status.temperature ?? 0.2,
      extra_headers: Object.keys(status.extra_headers ?? {}).length
        ? JSON.stringify(status.extra_headers, null, 2)
        : '',
    });
  };

  const normalizeLLMConfigPayload = async (): Promise<LLMConfigPayload> => {
    const values = await llmForm.validateFields();
    let extraHeaders: Record<string, string> | string = {};
    if (typeof values.extra_headers === 'string' && values.extra_headers.trim()) {
      try {
        extraHeaders = JSON.parse(values.extra_headers) as Record<string, string>;
      } catch {
        throw new Error('额外请求头必须是合法 JSON 对象');
      }
    }
    return {
      provider: values.provider,
      base_url: values.base_url?.trim() ?? '',
      api_key: values.api_key?.trim() ?? '',
      clear_api_key: values.clear_api_key ?? false,
      api_path: values.api_path?.trim() ?? '/chat/completions',
      model_name: values.model_name?.trim() ?? '',
      timeout_seconds: values.timeout_seconds ?? 30,
      temperature: values.temperature ?? 0.2,
      extra_headers: extraHeaders,
    };
  };

  const handleOpenLLMConfig = async () => {
    try {
      const status = llmStatus ?? (await refreshLLMStatus());
      fillLLMForm(status);
      setLlmTestResult(undefined);
      setLlmConfigOpen(true);
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const refreshAssignmentContext = async (assignmentId: number) => {
    const [detailData, progressData, resultData] = await Promise.all([
      api.getAssignment(assignmentId),
      api.getProgress(assignmentId),
      api.listResults(assignmentId),
    ]);
    setSelectedAssignment(detailData);
    setProgress(progressData);
    setResults(resultData);
  };

  /* ---------- Effects ---------- */
  useEffect(() => {
    Promise.all([refreshAssignments(), refreshLLMStatus()]).catch((e: Error) =>
      messageApi.error(e.message)
    );
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    refreshAssignmentContext(selectedId).catch((e: Error) => messageApi.error(e.message));
    const socket = api.progressSocket(selectedId);
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data) as ProgressResponse;
      setProgress(payload);
      api
        .listResults(selectedId)
        .then((r) => setResults(r))
        .catch(() => undefined);
      if (payload.status !== 'grading') {
        api
          .getAssignment(selectedId)
          .then((detailData) => setSelectedAssignment(detailData))
          .catch(() => undefined);
        api
          .listAssignments()
          .then((list) => setAssignments(list))
          .catch(() => undefined);
      }
    };
    socket.onopen = () => socket.send('subscribe');
    socket.onerror = () => {
      api.getProgress(selectedId).then(setProgress).catch(() => undefined);
    };
    return () => socket.close();
  }, [selectedId]);

  /* ---------- Handlers ---------- */
  const handleActivate = async () => {
    if (!selectedId) return;
    try {
      await api.activateAssignment(selectedId);
      messageApi.success('作业已启用，可以上传学生代码');
      await refreshAssignmentContext(selectedId);
      await refreshAssignments();
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const handleCreateAssignment = async (values: Record<string, string | number>) => {
    if (!assignmentFiles[0]?.originFileObj) {
      messageApi.warning('请先上传标准答案文件');
      return;
    }
    const formData = new FormData();
    Object.entries(values).forEach(([key, value]) => formData.append(key, String(value)));
    formData.append('reference_file', assignmentFiles[0].originFileObj as File);
    setSubmitting(true);
    try {
      const created = await api.createAssignment(formData);
      messageApi.success('作业创建成功');
      form.resetFields();
      setAssignmentFiles([]);
      setCreateOpen(false);
      await refreshAssignments();
      setSelectedId(created.assignment_id);
    } catch (e) {
      messageApi.error((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleUploadSubmissions = async () => {
    if (!selectedId) {
      messageApi.warning('请先选择作业');
      return;
    }
    if (!submissionFiles.length) {
      messageApi.warning('请先选择学生代码文件');
      return;
    }
    const formData = new FormData();
    submissionFiles.forEach((file) => {
      if (file.originFileObj) {
        formData.append('files', file.originFileObj as File);
      }
    });
    try {
      const result = await api.uploadSubmissions(selectedId, formData);
      messageApi.success(`导入完成：成功 ${result.success_count}，失败 ${result.failed_count}`);
      setSubmissionFiles([]);
      await refreshAssignmentContext(selectedId);
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const handleStartGrading = async () => {
    if (!selectedId) {
      messageApi.warning('请先选择作业');
      return;
    }
    setGrading(true);
    try {
      const result = await api.startGrading(selectedId);
      messageApi.success(`已启动 ${result.started_count} 个批阅任务`);
      await refreshAssignmentContext(selectedId);
      await refreshLLMStatus();
    } catch (e) {
      messageApi.error((e as Error).message);
    } finally {
      setGrading(false);
    }
  };

  const handleSaveLLMConfig = async () => {
    setLlmConfigSaving(true);
    try {
      const payload = await normalizeLLMConfigPayload();
      const status = await api.updateLLMSettings(payload);
      setLlmStatus(status);
      fillLLMForm(status);
      setLlmTestResult(undefined);
      messageApi.success('模型配置已保存');
      setLlmConfigOpen(false);
    } catch (e) {
      messageApi.error((e as Error).message);
    } finally {
      setLlmConfigSaving(false);
    }
  };

  const handleTestLLMConfig = async () => {
    setLlmTesting(true);
    try {
      const payload = await normalizeLLMConfigPayload();
      const result = await api.testLLMSettings(payload);
      setLlmTestResult(result);
      if (result.success) {
        messageApi.success(result.message);
      } else {
        messageApi.warning(result.message);
      }
    } catch (e) {
      messageApi.error((e as Error).message);
    } finally {
      setLlmTesting(false);
    }
  };

  const openDetail = async (resultId: number) => {
    try {
      const data = await api.getResult(resultId);
      setDetail(data);
      setDetailOpen(true);
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const retryTask = async (taskId: number) => {
    try {
      await api.retryTask(taskId);
      messageApi.success('已加入重试队列');
      if (selectedId) await refreshAssignmentContext(selectedId);
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const isGrading = progress.status === 'grading';

  const handleEditAssignment = () => {
    if (!selectedAssignment) return;
    editForm.setFieldsValue({
      title: selectedAssignment.title,
      description: selectedAssignment.description,
      requirements: selectedAssignment.requirements,
      grading_rubric: selectedAssignment.grading_rubric,
      full_score: selectedAssignment.full_score,
    });
    setEditAssignmentOpen(true);
  };

  const handleSaveAssignment = async (values: Record<string, string | number>) => {
    if (!selectedId) return;
    try {
      await api.updateAssignment(selectedId, values);
      messageApi.success('作业已更新');
      setEditAssignmentOpen(false);
      await refreshAssignmentContext(selectedId);
      await refreshAssignments();
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const handleDeleteAssignment = () => {
    if (!selectedId) return;
    modal.confirm({
      title: '确认删除作业',
      content: '删除后将清除所有关联的学生提交、批阅任务和结果，且无法恢复。确认删除？',
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      async onOk() {
        try {
          await api.deleteAssignment(selectedId!);
          messageApi.success('作业已删除');
          setSelectedId(undefined);
          setSelectedAssignment(undefined);
          setProgress(initialProgress);
          setResults([]);
          await refreshAssignments();
        } catch (e) {
          messageApi.error((e as Error).message);
        }
      },
    });
  };

  const handleEditResult = () => {
    if (!detail) return;
    resultForm.setFieldsValue({
      suggested_score: detail.suggested_score,
      overall_comment: detail.overall_comment,
      ...Object.fromEntries(
        Object.entries(detail.dimension_scores).map(([k, v]) => [`dim_${k}`, v])
      ),
    });
    setEditingResult(true);
  };

  const handleSaveResult = async () => {
    if (!detail) return;
    try {
      const values = await resultForm.validateFields();
      const dimension_scores: Record<string, number> = {};
      for (const key of Object.keys(detail.dimension_scores)) {
        dimension_scores[key] = values[`dim_${key}`];
      }
      await api.updateResult(detail.result_id, {
        suggested_score: values.suggested_score,
        dimension_scores,
        overall_comment: values.overall_comment,
      });
      messageApi.success('成绩已更新');
      setEditingResult(false);
      // Refresh detail
      const updated = await api.getResult(detail.result_id);
      setDetail(updated);
      if (selectedId) await refreshAssignmentContext(selectedId);
    } catch (e) {
      messageApi.error((e as Error).message);
    }
  };

  const handleResetResult = (resultId: number) => {
    modal.confirm({
      title: '确认重置批阅结果',
      content: '重置后将清空本次评分结果，并恢复为待批阅状态。确认继续？',
      okText: '重置',
      cancelText: '取消',
      async onOk() {
        try {
          await api.deleteResult(resultId);
          messageApi.success('结果已重置，可重新批阅');
          if (selectedId) await refreshAssignmentContext(selectedId);
        } catch (e) {
          messageApi.error((e as Error).message);
        }
      },
    });
  };

  const handleDeleteTaskRecord = (taskId: number) => {
    modal.confirm({
      title: '确认删除批阅记录',
      content: '删除后这条批阅记录会从列表中移除，且无法直接恢复。确认删除？',
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      async onOk() {
        try {
          await api.deleteTaskRecord(taskId);
          messageApi.success('批阅记录已删除');
          if (detail?.task_id === taskId) {
            setDetailOpen(false);
            setDetail(undefined);
          }
          if (selectedId) await refreshAssignmentContext(selectedId);
        } catch (e) {
          messageApi.error((e as Error).message);
        }
      },
    });
  };

  /* ---------- Table columns ---------- */
  const columns = [
    {
      title: '学号',
      dataIndex: 'student_no',
      key: 'student_no',
      width: 120,
      render: (v: string) => v || <Text type="secondary">未识别</Text>,
    },
    { title: '姓名', dataIndex: 'student_name', key: 'student_name', width: 100 },
    { title: '文件名', dataIndex: 'filename', key: 'filename', ellipsis: true },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 120,
      render: (status: string, record: ResultSummary) => {
        const m = TASK_STATUS_MAP[status];
        const tag = <Tag color={m?.color ?? 'default'}>{m?.label ?? status}</Tag>;
        if (status === 'failed' && record.error_message) {
          return <Tooltip title={record.error_message}><span style={{ cursor: 'pointer' }}>{tag}</span></Tooltip>;
        }
        if (status === 'processing' && record.progress_message) {
          return <Tooltip title={record.progress_message}><span>{tag}</span></Tooltip>;
        }
        return tag;
      },
    },
    {
      title: '建议得分',
      dataIndex: 'suggested_score',
      key: 'suggested_score',
      width: 100,
      render: (v: number | null) =>
        v != null ? <Text strong>{v}</Text> : <Text type="secondary">--</Text>,
    },
    {
      title: '风险标签',
      dataIndex: 'risk_flags',
      key: 'risk_flags',
      width: 280,
      render: (flags: string[]) =>
        flags?.length ? (
          <div className="risk-tags-cell">
            {flags.map((f) => (
              <Tooltip key={f} title={f}>
                <Tag color="orange" className="risk-tag-item">
                  {f}
                </Tag>
              </Tooltip>
            ))}
          </div>
        ) : (
          <Text type="secondary">无</Text>
        ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 260,
      render: (_: unknown, record: ResultSummary) => (
        <Space>
          {record.result_id > 0 && (
            <Button
              type="link"
              size="small"
              onClick={() => openDetail(record.result_id)}
            >
              查看
            </Button>
          )}
          {record.status === 'failed' && (
            <>
              <Button
                type="link"
                size="small"
                onClick={() => {
                  modal.error({
                    title: `${record.student_name || record.filename} 批阅失败`,
                    content: record.error_message || '未知错误',
                    width: 520,
                  });
                }}
              >
                查看原因
              </Button>
            </>
          )}
          {(record.status === 'failed' || record.status === 'pending') && (
            <Button
              type="link"
              size="small"
              disabled={isGrading}
              onClick={() => retryTask(record.task_id)}
            >
              {record.status === 'pending' ? '开始批阅' : '重试'}
            </Button>
          )}
          {record.result_id > 0 && (
            <Button
              type="link"
              size="small"
              disabled={isGrading}
              onClick={() => handleResetResult(record.result_id)}
            >
              重置
            </Button>
          )}
          <Button
            type="link"
            size="small"
            danger
            disabled={isGrading}
            onClick={() => handleDeleteTaskRecord(record.task_id)}
          >
            删除
          </Button>
        </Space>
      ),
    },
  ];

  /* ---------- LLM badge ---------- */
  const llmBadge = llmStatus ? (
    <div
      className={`llm-badge ${llmStatus.ready ? 'ready' : llmStatus.using_mock_fallback ? 'mock' : 'error'}`}
    >
      <RobotOutlined />
      <span>
        {llmStatus.provider} / {llmStatus.model_name || '未设置'}
      </span>
    </div>
  ) : null;

  /* ---------- Render ---------- */
  return (
    <Layout style={{ minHeight: '100vh', background: '#f5f5f5' }}>
      {contextHolder}

      {/* ===== Top Navigation ===== */}
      <Header className="top-header">
        <div className="header-brand">
          <div className="header-logo">A</div>
          <span className="header-title">代码作业自动批阅系统</span>
        </div>
        <div className="header-actions">
          {llmBadge}
          {selectedId && (
            <Button
              icon={<DownloadOutlined />}
              href={api.exportResults(selectedId)}
              target="_blank"
            >
              导出结果
            </Button>
          )}
          <Button
            type="primary"
            icon={<PlayCircleOutlined />}
            onClick={handleStartGrading}
            loading={grading}
          >
            启动批阅
          </Button>
        </div>
      </Header>

      {/* ===== Page Content ===== */}
      <Content>
        <div className="page-body">
          <Row gutter={[20, 20]}>
            {/* ---- Left: Main Content ---- */}
            <Col xs={24} lg={16}>
              {/* Assignment Info */}
              {selectedAssignment ? (
                <Card
                  className="section-card"
                  title="作业信息"
                  extra={
                    <Space>
                      {selectedAssignment.status === 'draft' && (
                        <Button type="primary" size="small" onClick={handleActivate}>
                          启用作业
                        </Button>
                      )}
                      <Button
                        size="small"
                        icon={<EditOutlined />}
                        disabled={isGrading}
                        onClick={handleEditAssignment}
                      >
                        编辑
                      </Button>
                      <Button
                        size="small"
                        danger
                        icon={<DeleteOutlined />}
                        disabled={isGrading}
                        onClick={handleDeleteAssignment}
                      >
                        删除
                      </Button>
                      <Tag color={STATUS_MAP[selectedAssignment.status]?.color ?? 'default'}>
                        {STATUS_MAP[selectedAssignment.status]?.label ??
                          selectedAssignment.status}
                      </Tag>
                    </Space>
                  }
                >
                  <div className="info-grid">
                    <div className="info-item">
                      <span className="info-label">作业标题：</span>
                      <span className="info-value">{selectedAssignment.title}</span>
                    </div>
                    <div className="info-item">
                      <span className="info-label">满分：</span>
                      <span className="info-value">{selectedAssignment.full_score} 分</span>
                    </div>
                    <div className="info-item">
                      <span className="info-label">参考答案：</span>
                      <span className="info-value">
                        {selectedAssignment.reference_filename}
                      </span>
                    </div>
                    <div className="info-item">
                      <span className="info-label">创建时间：</span>
                      <span className="info-value">{selectedAssignment.created_at}</span>
                    </div>
                  </div>
                  {selectedAssignment.description && (
                    <div className="assignment-description">
                      {selectedAssignment.description}
                    </div>
                  )}
                </Card>
              ) : (
                <Card className="section-card">
                  <div className="empty-card">
                    <Empty description="请先创建或选择一个作业" />
                  </div>
                </Card>
              )}

              {/* Progress */}
              <Card className="section-card" title="批阅进度">
                <Row gutter={[16, 16]} className="stat-grid">
                  <Col xs={12} md={6}>
                    <Statistic title="总任务" value={progress.total_count} />
                  </Col>
                  <Col xs={12} md={6}>
                    <Statistic
                      title="处理中"
                      value={progress.processing_count}
                      valueStyle={{ color: '#1677ff' }}
                    />
                  </Col>
                  <Col xs={12} md={6}>
                    <Statistic
                      title="已完成"
                      value={progress.success_count}
                      valueStyle={{ color: '#52c41a' }}
                      prefix={<CheckCircleOutlined />}
                    />
                  </Col>
                  <Col xs={12} md={6}>
                    <Statistic
                      title="失败"
                      value={progress.failed_count}
                      valueStyle={{ color: progress.failed_count ? '#ff4d4f' : undefined }}
                      prefix={progress.failed_count ? <ExclamationCircleOutlined /> : undefined}
                    />
                  </Col>
                </Row>
                <Progress
                  percent={completionPercent}
                  status={progress.failed_count ? 'exception' : 'active'}
                  style={{ marginTop: 20 }}
                />
                <div className="latest-message">
                  {progress.latest_message || '等待批阅启动'}
                </div>
              </Card>

              {/* Results Table */}
              <Card className="section-card result-card" title="批阅结果">
                <Table
                  rowKey="task_id"
                  columns={columns}
                  dataSource={results}
                  pagination={{ pageSize: 8, showTotal: (t) => `共 ${t} 条数据` }}
                  size="middle"
                />
              </Card>
            </Col>

            {/* ---- Right: Sidebar ---- */}
            <Col xs={24} lg={8}>
              {/* Assignment List */}
              <Card
                className="section-card"
                title="作业清单"
                extra={
                  <Space>
                    <Button
                      size="small"
                      icon={<ReloadOutlined />}
                      onClick={() => refreshAssignments()}
                    >
                      刷新
                    </Button>
                    <Button
                      size="small"
                      type="primary"
                      icon={<PlusOutlined />}
                      onClick={() => setCreateOpen(true)}
                    >
                      新建
                    </Button>
                  </Space>
                }
              >
                {assignments.length ? (
                  <List
                    dataSource={assignments}
                    renderItem={(item) => (
                      <List.Item
                        className={
                          item.id === selectedId ? 'assignment-item active' : 'assignment-item'
                        }
                        onClick={() => setSelectedId(item.id)}
                      >
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="assignment-title">{item.title}</div>
                          <Text type="secondary" style={{ fontSize: 12 }} ellipsis>
                            {item.description}
                          </Text>
                        </div>
                        <Tag color={STATUS_MAP[item.status]?.color ?? 'default'}>
                          {STATUS_MAP[item.status]?.label ?? item.status}
                        </Tag>
                      </List.Item>
                    )}
                  />
                ) : (
                  <Empty description="暂无作业" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                )}
              </Card>

              {/* Student Upload */}
              <Card
                className="section-card upload-card"
                title="学生代码导入"
                extra={
                  <Button
                    size="small"
                    type="primary"
                    icon={<CloudUploadOutlined />}
                    onClick={handleUploadSubmissions}
                  >
                    开始导入
                  </Button>
                }
              >
                <Upload.Dragger
                  beforeUpload={() => false}
                  multiple
                  fileList={submissionFiles}
                  onChange={({ fileList }) => setSubmissionFiles(fileList)}
                >
                  <p className="ant-upload-drag-icon">
                    <FileSearchOutlined style={{ color: '#1677ff' }} />
                  </p>
                  <p className="ant-upload-text">拖拽或点击选择学生 Python 文件</p>
                  <p className="ant-upload-hint">推荐文件名格式：学号_姓名.py</p>
                </Upload.Dragger>
              </Card>

              {/* Model Status */}
              <Card
                className="section-card"
                title="模型接入状态"
                extra={
                  <Space>
                    <Button
                      size="small"
                      icon={<ReloadOutlined />}
                      onClick={() => refreshLLMStatus()}
                    >
                      刷新
                    </Button>
                    <Button
                      size="small"
                      type="primary"
                      icon={<SettingOutlined />}
                      onClick={handleOpenLLMConfig}
                    >
                      配置
                    </Button>
                  </Space>
                }
              >
                <Space direction="vertical" size={10} style={{ width: '100%' }}>
                  <Space wrap>
                    <Tag
                      color={
                        llmStatus?.ready
                          ? 'green'
                          : llmStatus?.using_mock_fallback
                            ? 'blue'
                            : 'orange'
                      }
                    >
                      {llmStatus?.provider ?? 'unknown'}
                    </Tag>
                    <Tag>{llmStatus?.model_name ?? '未设置模型'}</Tag>
                  </Space>
                  <Text type="secondary">{llmStatus?.message ?? '正在读取模型状态...'}</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    API Key：
                    {llmStatus?.api_key_configured
                      ? `已保存（${llmStatus.api_key_masked || '已隐藏'}）`
                      : '未设置'}
                  </Text>
                  {llmStatus?.base_url && (
                    <Text type="secondary" style={{ fontSize: 12, wordBreak: 'break-all' }}>
                      网关：{llmStatus.base_url}
                    </Text>
                  )}
                  {llmStatus?.provider !== 'mock' && (
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      路径：{llmStatus?.api_path || '/chat/completions'} ｜ 超时：
                      {llmStatus?.timeout_seconds ?? 30} 秒
                    </Text>
                  )}
                </Space>
              </Card>
            </Col>
          </Row>
        </div>
      </Content>

      <Modal
        title="模型接口配置"
        open={llmConfigOpen}
        onCancel={() => setLlmConfigOpen(false)}
        onOk={handleSaveLLMConfig}
        okText="保存配置"
        confirmLoading={llmConfigSaving}
        width={700}
        className="create-modal"
        footer={[
          <Button key="cancel" onClick={() => setLlmConfigOpen(false)}>
            取消
          </Button>,
          <Button key="test" loading={llmTesting} onClick={handleTestLLMConfig}>
            测试连接
          </Button>,
          <Button key="save" type="primary" loading={llmConfigSaving} onClick={handleSaveLLMConfig}>
            保存配置
          </Button>,
        ]}
      >
        <Form layout="vertical" form={llmForm} style={{ marginTop: 16 }}>
          <Row gutter={16}>
            <Col span={10}>
              <Form.Item label="模型类型" name="provider" rules={[{ required: true, message: '请选择模型类型' }]}>
                <Select
                  options={[
                    { label: '本地 Mock', value: 'mock' },
                    { label: 'OpenAI 兼容接口', value: 'openai-compatible' },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col span={14}>
              <Form.Item label="模型名称" name="model_name">
                <Input placeholder={currentProvider === 'mock' ? 'Mock 模式无需填写' : '例如：gpt-4o-mini'} disabled={currentProvider === 'mock'} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="接口地址" name="base_url">
            <Input placeholder={currentProvider === 'mock' ? 'Mock 模式无需填写' : '例如：https://api.openai.com/v1'} disabled={currentProvider === 'mock'} />
          </Form.Item>
          <Row gutter={16}>
            <Col span={16}>
              <Form.Item label="API Key" name="api_key" extra={llmStatus?.api_key_configured ? `当前已保存密钥：${llmStatus.api_key_masked || '已隐藏'}；留空表示保持不变。` : '保存后仅在后端持久化，不会完整回显到页面。'}>
                <Input.Password placeholder={currentProvider === 'mock' ? 'Mock 模式无需填写' : '输入新的 API Key'} disabled={currentProvider === 'mock'} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item label="清空已保存密钥" name="clear_api_key">
                <Select
                  disabled={currentProvider === 'mock'}
                  options={[
                    { label: '否', value: false },
                    { label: '是', value: true },
                  ]}
                />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item label="接口路径" name="api_path">
                <Input placeholder="/chat/completions" disabled={currentProvider === 'mock'} />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item label="超时（秒）" name="timeout_seconds">
                <InputNumber min={1} max={120} style={{ width: '100%' }} disabled={currentProvider === 'mock'} />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item label="温度" name="temperature">
                <InputNumber min={0} max={2} step={0.1} style={{ width: '100%' }} disabled={currentProvider === 'mock'} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="额外请求头（JSON，可选）" name="extra_headers">
            <Input.TextArea rows={4} placeholder={'例如：{\n  "X-Trace-Id": "demo"\n}'} disabled={currentProvider === 'mock'} />
          </Form.Item>
          {llmTestResult && (
            <Alert
              showIcon
              type={llmTestResult.success ? 'success' : 'error'}
              message={llmTestResult.message}
              description={
                <Space direction="vertical" size={4} style={{ width: '100%' }}>
                  {llmTestResult.latency_ms != null && <span>响应耗时：{llmTestResult.latency_ms} ms</span>}
                  {llmTestResult.base_url && <span>测试地址：{llmTestResult.base_url}</span>}
                  {llmTestResult.response_excerpt && <span>返回摘要：{llmTestResult.response_excerpt}</span>}
                </Space>
              }
            />
          )}
        </Form>
      </Modal>

      {/* ===== Create Assignment Modal ===== */}
      <Modal
        title="新建作业"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        footer={null}
        width={640}
        destroyOnClose
        className="create-modal"
      >
        <Form
          layout="vertical"
          form={form}
          onFinish={handleCreateAssignment}
          style={{ marginTop: 16 }}
        >
          <Form.Item
            label="作业标题"
            name="title"
            rules={[{ required: true, message: '请输入作业标题' }]}
          >
            <Input placeholder="例如：链表反转实现" />
          </Form.Item>
          <Form.Item
            label="作业简介"
            name="description"
            rules={[{ required: true, message: '请输入作业简介' }]}
          >
            <Input.TextArea rows={2} placeholder="说明作业主题和背景" />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                label="作业要求"
                name="requirements"
                rules={[{ required: true, message: '请输入作业要求' }]}
              >
                <Input.TextArea rows={4} placeholder="输入/输出、函数要求、边界条件等" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                label="评分细则"
                name="grading_rubric"
                rules={[{ required: true, message: '请输入评分细则' }]}
              >
                <Input.TextArea rows={4} placeholder="如：正确性 60 分，规范性 20 分" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={8}>
              <Form.Item
                label="满分"
                name="full_score"
                initialValue={100}
                rules={[{ required: true, message: '请输入满分' }]}
              >
                <Input type="number" />
              </Form.Item>
            </Col>
            <Col span={16}>
              <Form.Item label="标准答案文件 (.py)">
                <Upload
                  beforeUpload={() => false}
                  maxCount={1}
                  fileList={assignmentFiles}
                  onChange={({ fileList }) => setAssignmentFiles(fileList)}
                  accept=".py"
                >
                  <Button icon={<CloudUploadOutlined />}>选择标准答案</Button>
                </Upload>
              </Form.Item>
            </Col>
          </Row>
          <Button type="primary" htmlType="submit" loading={submitting} block size="large">
            创建作业
          </Button>
        </Form>
      </Modal>

      {/* ===== Detail Drawer ===== */}
      <Drawer
        title={detail?.student_name ? `${detail.student_name} 的批阅详情` : '批阅详情'}
        open={detailOpen}
        onClose={() => { setDetailOpen(false); setEditingResult(false); }}
        width={760}
        className="detail-drawer"
        extra={
          detail && !editingResult ? (
            <Button size="small" icon={<EditOutlined />} disabled={isGrading} onClick={handleEditResult}>
              手动调分
            </Button>
          ) : detail && editingResult ? (
            <Space>
              <Button size="small" onClick={() => setEditingResult(false)}>取消</Button>
              <Button size="small" type="primary" onClick={handleSaveResult}>保存</Button>
            </Space>
          ) : null
        }
      >
        {detail && (
          <div>
            {editingResult ? (
              <Form form={resultForm} layout="vertical">
                {/* Editable Score */}
                <div className="detail-section">
                  <Form.Item label="建议得分" name="suggested_score" rules={[{ required: true }]}>
                    <InputNumber min={0} max={selectedAssignment?.full_score ?? 100} style={{ width: 120 }} />
                  </Form.Item>
                  <Form.Item label="总评" name="overall_comment" rules={[{ required: true }]}>
                    <Input.TextArea rows={3} />
                  </Form.Item>
                </div>
                {/* Editable Dimension Scores */}
                <div className="detail-section">
                  <div className="detail-section-title">维度评分</div>
                  <Row gutter={16}>
                    {Object.keys(detail.dimension_scores).map((key) => (
                      <Col span={8} key={key}>
                        <Form.Item label={key} name={`dim_${key}`} rules={[{ required: true }]}>
                          <InputNumber min={0} style={{ width: '100%' }} />
                        </Form.Item>
                      </Col>
                    ))}
                  </Row>
                </div>
              </Form>
            ) : (
              <>
                {/* Score */}
                <div className="detail-section">
                  <div className="detail-score">
                    <span className="detail-score-value">{detail.suggested_score ?? 0}</span>
                    <span className="detail-score-suffix">
                      / {selectedAssignment?.full_score ?? 100} 分
                    </span>
                  </div>
                  <Paragraph style={{ marginBottom: 12 }}>{detail.overall_comment}</Paragraph>
                  {detail.risk_flags.length > 0 && (
                    <Space wrap>
                      {detail.risk_flags.map((flag) => (
                        <Tag key={flag} color="error">
                          {flag}
                        </Tag>
                      ))}
                    </Space>
                  )}
                </div>

                {/* Dimension Scores */}
                <div className="detail-section">
                  <div className="detail-section-title">维度评分</div>
                  <div className="dimension-grid">
                    {Object.entries(detail.dimension_scores).map(([key, value]) => (
                      <div className="dimension-item" key={key}>
                        <Statistic title={key} value={value} />
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}

            {/* Strengths */}
            <div className="detail-section">
              <div className="detail-section-title">优点</div>
              <List
                size="small"
                dataSource={detail.strengths}
                renderItem={(item) => (
                  <List.Item className="detail-list-item">
                    <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 8 }} />
                    {item}
                  </List.Item>
                )}
              />
            </div>

            {/* Issues */}
            <div className="detail-section">
              <div className="detail-section-title">问题</div>
              <List
                size="small"
                dataSource={detail.issues}
                renderItem={(item) => (
                  <List.Item className="detail-list-item">
                    <ExclamationCircleOutlined style={{ color: '#faad14', marginRight: 8 }} />
                    {item}
                  </List.Item>
                )}
              />
            </div>

            {/* Suggestions */}
            <div className="detail-section">
              <div className="detail-section-title">改进建议</div>
              <List
                size="small"
                dataSource={detail.suggestions}
                renderItem={(item) => (
                  <List.Item className="detail-list-item">{item}</List.Item>
                )}
              />
            </div>

            {/* Rule Check */}
            <div className="detail-section">
              <div className="detail-section-title">规则校验结果</div>
              <pre className="code-block">{JSON.stringify(detail.rule_check, null, 2)}</pre>
            </div>

            {/* Source Code */}
            <div className="detail-section">
              <div className="detail-section-title">学生代码</div>
              <pre className="code-block">{detail.source_code}</pre>
            </div>
          </div>
        )}
      </Drawer>

      {/* ===== Edit Assignment Modal ===== */}
      <Modal
        title="编辑作业"
        open={editAssignmentOpen}
        onCancel={() => setEditAssignmentOpen(false)}
        footer={null}
        width={640}
        destroyOnClose
      >
        <Form
          layout="vertical"
          form={editForm}
          onFinish={handleSaveAssignment}
          style={{ marginTop: 16 }}
        >
          <Form.Item
            label="作业标题"
            name="title"
            rules={[{ required: true, message: '请输入作业标题' }]}
          >
            <Input />
          </Form.Item>
          <Form.Item
            label="作业简介"
            name="description"
            rules={[{ required: true, message: '请输入作业简介' }]}
          >
            <Input.TextArea rows={2} />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                label="作业要求"
                name="requirements"
                rules={[{ required: true, message: '请输入作业要求' }]}
              >
                <Input.TextArea rows={4} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                label="评分细则"
                name="grading_rubric"
                rules={[{ required: true, message: '请输入评分细则' }]}
              >
                <Input.TextArea rows={4} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item
            label="满分"
            name="full_score"
            rules={[{ required: true, message: '请输入满分' }]}
          >
            <InputNumber min={1} style={{ width: 120 }} />
          </Form.Item>
          <Button type="primary" htmlType="submit" block size="large">
            保存修改
          </Button>
        </Form>
      </Modal>
    </Layout>
  );
}

export default function App() {
  return (
    <AntApp>
      <AppBody />
    </AntApp>
  );
}
