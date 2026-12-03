<template>
  <ion-page>
    <ion-header class="ion-no-border">
      <ion-toolbar mode="md">
        <ion-buttons slot="start">
          <ion-menu-button color="dark"></ion-menu-button>
        </ion-buttons>
        <ion-title>{{ t('homework.title') }}</ion-title>
      </ion-toolbar>
    </ion-header>

    <ion-content class="ion-padding gray-bg">
      <!-- Student Header Badge -->
      <StudentHeaderBadge />

      <!-- Loading State -->
      <div v-if="loading" class="loading-center">
        <ion-spinner name="crescent" color="primary"/>
        <p>{{ t('homework.loading') }}</p>
      </div>

      <div class="fade-in" v-else>
        <div v-if="homeworks.length === 0" class="empty-state">
          📚 {{ t('homework.empty') }}
        </div>
        <div v-for="item in homeworks" :key="item.id" class="premium-card homework-card ion-padding">
          <div class="hw-top">
            <div class="subject-tags">
              <span class="subject-badge">{{ item.subject || t('homework.subject') }}</span>
              <span v-if="item.sub_subject" class="sub-subject-badge">{{ item.sub_subject }}</span>
            </div>
            <div class="due-timer">
              <ion-icon :icon="timeOutline"></ion-icon>
              <span>{{ formatDate(item.date_due) }}</span>
            </div>
          </div>
          <h3 
            :dir="isArabic(getLocalizedTitle(item)) ? 'rtl' : 'ltr'"
            :class="{ 'ar-content': isArabic(getLocalizedTitle(item)) }"
          >
            {{ getLocalizedTitle(item) }}
          </h3>
          <p 
            :dir="isArabic(getLocalizedDescription(item)) ? 'rtl' : 'ltr'"
            :class="{ 'ar-content': isArabic(getLocalizedDescription(item)) }"
          >
            {{ getLocalizedDescription(item) }}
          </p>
          
          <!-- Pièces jointes multiples -->
          <div v-if="getItemAttachments(item).length > 0" class="hw-attachments-container">
            <div class="hw-attachments-label">
              <ion-icon :icon="attachOutline"></ion-icon>
              <span>Documents &amp; Fichiers joints ({{ getItemAttachments(item).length }}) :</span>
            </div>
            <div class="hw-attachments-grid">
              <div 
                v-for="(att, idx) in getItemAttachments(item)" 
                :key="att.id || idx" 
                class="hw-attachment-chip"
                @click.stop="downloadSingleAttachment(att)"
              >
                <ion-icon :icon="getFileIcon(att.name, att.mimetype)" class="chip-file-icon"></ion-icon>
                <span class="chip-file-name">{{ att.name }}</span>
                <span v-if="att.size" class="chip-file-size">{{ att.size }}</span>
                <ion-icon :icon="downloadOutline" class="chip-dl-icon"></ion-icon>
              </div>
            </div>
          </div>

          <div class="hw-bottom">
            <div class="status-indicator">
              <div class="status-dot" :class="item.state"></div>
              <span :class="'status-text-' + item.state">
                {{ item.state === 'done' ? t('homework.statusDone') : (item.state === 'not_done' ? t('homework.statusNotDone') : t('homework.statusDraft')) }}
              </span>
            </div>
            <ion-button 
              v-if="item.state === 'draft' || item.state === 'not_done'"
              size="small" 
              fill="clear" 
              class="done-btn"
              @click.stop="toggleStatus(item)"
            >
              ✓ {{ t('homework.markDone') }}
            </ion-button>
            <ion-button 
              v-else-if="item.state === 'done'"
              size="small" 
              fill="clear" 
              class="undo-btn"
              @click.stop="toggleStatus(item)"
            >
              ↩ {{ t('homework.markUndone') }}
            </ion-button>
          </div>
        </div>
      </div>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import {
  IonPage, IonHeader, IonToolbar, IonTitle, IonContent,
  IonIcon, IonSpinner, IonButton, IonButtons, IonMenuButton
} from '@ionic/vue';
import { 
  timeOutline, 
  attachOutline, 
  downloadOutline, 
  documentTextOutline, 
  imageOutline, 
  videocamOutline 
} from 'ionicons/icons';
import { ref, onMounted, onUnmounted } from 'vue';
import { odoo } from '@/services/odoo';
import { apiRequest, getApiBaseUrl } from '@/services/api';
import { downloadBase64File } from '@/services/fileDownloader';
import { useRouter } from 'vue-router';
import { useI18n } from '@/services/translationService';
import StudentHeaderBadge from '@/components/StudentHeaderBadge.vue';

const { t, locale } = useI18n();

const router = useRouter();
const homeworks = ref<any[]>([]);
const currentStudentId = ref<number | null>(null);
const loading = ref(true);

const isArabic = (text: string) => /[\u0600-\u06FF]/.test(text || '');

const getLocalizedTitle = (item: any) => {
  if (locale.value === 'ar' && item.title_ar && item.title_fr) return item.title_ar;
  if (locale.value === 'fr' && item.title_fr && item.title_ar) return item.title_fr;
  return item.title || item.title_ar || item.title_fr || '';
};

const getLocalizedDescription = (item: any) => {
  if (locale.value === 'ar' && item.description_ar && item.description_fr) return item.description_ar;
  if (locale.value === 'fr' && item.description_fr && item.description_ar) return item.description_fr;
  return item.description || item.description_ar || item.description_fr || '';
};

const formatDate = (dateStr: string) => {
  if (!dateStr) return '—';
  return new Date(dateStr).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
};

const getItemAttachments = (item: any) => {
  if (Array.isArray(item.attachments) && item.attachments.length > 0) {
    return item.attachments;
  }
  if (item.attachment) {
    return [{
      id: `legacy_${item.id}`,
      name: item.attachment_name || 'devoir_piece_jointe.pdf',
      datas: item.attachment,
      mimetype: 'application/pdf',
      url: null
    }];
  }
  return [];
};

const getFileIcon = (name: string = '', mime: string = '') => {
  const n = (name || '').toLowerCase();
  const m = (mime || '').toLowerCase();
  if (m.includes('image') || n.endsWith('.jpg') || n.endsWith('.jpeg') || n.endsWith('.png')) return imageOutline;
  if (m.includes('video') || n.endsWith('.mp4') || n.endsWith('.mov')) return videocamOutline;
  return documentTextOutline;
};

const downloadSingleAttachment = (att: any) => {
  if (!att) return;
  if (att.url) {
    const baseUrl = getApiBaseUrl();
    const targetUrl = att.url.startsWith('http') ? att.url : `${baseUrl}${att.url}`;
    window.open(targetUrl, '_blank');
  } else if (att.datas) {
    downloadBase64File(att.datas, att.name || 'devoir_piece_jointe.pdf');
  }
};

const fetchData = async () => {
  const config = odoo.userConfig;
  if (!config) {
    router.replace('/login');
    return;
  }
  loading.value = true;
  try {
    const students = await apiRequest('/api/school/student', { email: config.email });

    if (students && students.length > 0) {
      const selectedId = odoo.selectedStudentId;
      const student = students.find((s: any) => s.id === selectedId) || students[0];
      currentStudentId.value = student.id;
      const bodyWithId = { student_id: student.id };
      homeworks.value = await apiRequest('/api/school/homework', bodyWithId);
    }
  } catch (e: any) {
    console.error('Erreur chargement devoirs:', e);
    if (e.message?.includes('401') || e.message?.includes('Not logged in')) {
      odoo.logout();
      router.replace('/login');
    }
  } finally {
    loading.value = false;
  }
};

const toggleStatus = async (item: any) => {
  try {
    const newState = item.state === 'done' ? 'draft' : 'done';
    const sId = currentStudentId.value || odoo.selectedStudentId;
    await apiRequest('/api/school/homework/status', {
      homework_id: item.id,
      student_id: sId,
      state: newState
    });
    item.state = newState;
  } catch (e) {
    console.error('Failed to update status', e);
  }
};

const handleStudentChanged = () => {
  fetchData();
};

onMounted(() => {
  fetchData();
  window.addEventListener('student-changed', handleStudentChanged);
});

onUnmounted(() => {
  window.removeEventListener('student-changed', handleStudentChanged);
});
</script>

<style scoped>
.gray-bg {
  --background: #f8fafc;
}

/* Loading */
.loading-center {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 0;
  gap: 15px;
  color: #94a3b8;
}

.empty-state {
  text-align: center;
  padding: 40px 20px;
  color: #94a3b8;
  font-size: 1rem;
  font-weight: 500;
}

/* Devoirs */
.homework-card { margin-bottom: 16px; border-left: 4px solid #6366f1; background: #ffffff; }
.hw-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; gap: 8px; }
.subject-tags { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.subject-badge {
  padding: 4px 10px; border-radius: 8px;
  background: rgba(99, 102, 241, 0.1); color: #6366f1;
  font-size: 0.75rem; font-weight: 700;
}
.sub-subject-badge {
  padding: 3px 8px; border-radius: 6px;
  background: rgba(14, 165, 233, 0.1); color: #0284c7;
  font-size: 0.72rem; font-weight: 600;
}
.due-timer { display: flex; align-items: center; gap: 4px; color: #ef4444; font-size: 0.8rem; font-weight: 600; }
.homework-card h3 { margin: 0 0 6px; font-weight: 700; color: #1e293b; font-size: 1rem; }
.homework-card p { color: #64748b; font-size: 0.9rem; margin: 0 0 12px; }
.ar-content {
  text-align: right !important;
  direction: rtl !important;
  font-family: 'Cairo', 'Amiri', 'Segoe UI', Tahoma, sans-serif !important;
}

/* Multiple Attachments */
.hw-attachments-container {
  margin: 12px 0;
  padding: 10px 12px;
  background: #f8fafc;
  border-radius: 12px;
  border: 1px dashed #cbd5e1;
}

.hw-attachments-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.75rem;
  font-weight: 700;
  color: #475569;
  margin-bottom: 8px;
}

.hw-attachments-grid {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.hw-attachment-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  background: #ffffff;
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  cursor: pointer;
  transition: all 0.2s ease;
}

.hw-attachment-chip:active {
  transform: scale(0.98);
  background: #f1f5f9;
}

.chip-file-icon {
  font-size: 1.1rem;
  color: #6366f1;
  flex-shrink: 0;
}

.chip-file-name {
  font-size: 0.8rem;
  font-weight: 600;
  color: #1e293b;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.chip-file-size {
  font-size: 0.7rem;
  color: #94a3b8;
  font-weight: 500;
}

.chip-dl-icon {
  font-size: 1rem;
  color: #6366f1;
  flex-shrink: 0;
}

.hw-bottom {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 15px;
  padding-top: 10px;
  border-top: 1px solid #f1f5f9;
}

.status-indicator {
  display: flex; align-items: center; gap: 8px; font-size: 0.85rem; color: #64748b;
}
.status-dot { width: 8px; height: 8px; border-radius: 50%; background: #f59e0b; }
.status-dot.done { background: #10b981; }
.status-dot.not_done { background: #ef4444; }
.status-text-done { color: #10b981; font-weight: 700; }
.status-text-not_done { color: #ef4444; font-weight: 700; }
.status-text-draft { color: #d97706; font-weight: 600; }
.done-btn { --color: #10b981; font-weight: 700; font-size: 0.75rem; --padding-end: 0; }
.undo-btn { --color: #64748b; font-weight: 600; font-size: 0.75rem; --padding-end: 0; }
</style>
