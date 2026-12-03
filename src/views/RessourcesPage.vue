<template>
  <ion-page>
    <ion-header class="ion-no-border">
      <ion-toolbar mode="md">
        <ion-buttons slot="start">
          <ion-back-button v-if="isAdmin" default-href="/admin/inbox"></ion-back-button>
          <ion-menu-button v-else color="dark"></ion-menu-button>
        </ion-buttons>
        <ion-title>Ressources</ion-title>
      </ion-toolbar>
    </ion-header>

    <ion-content class="ion-padding gray-bg">
      <div class="fade-in">
        <!-- Student Header Badge (uniquement si un élève est actif) -->
        <StudentHeaderBadge v-if="odoo.selectedStudentId" />

        <div class="page-hero">
          <div class="hero-icon">📚</div>
          <h1>Ressources Pédagogiques</h1>
          <p>Cours, exercices et documents partagés</p>
        </div>

        <!-- Search bar -->
        <div class="search-box">
          <ion-icon :icon="searchOutline" class="search-icon"></ion-icon>
          <input v-model="searchQuery" placeholder="Rechercher une ressource..." class="search-input" />
        </div>

        <!-- Category filter -->
        <div class="category-scroll">
          <div v-for="cat in categories" :key="cat.id"
            :class="['cat-chip', { active: activeCategory === cat.id }]"
            @click="activeCategory = cat.id">
            {{ cat.icon }} {{ cat.label }}
          </div>
        </div>

        <div v-if="loading" class="loading-center">
          <ion-spinner name="crescent" color="primary" />
        </div>

        <div v-else-if="filteredResources.length === 0" class="empty-state-card">
          <ion-icon :icon="documentOutline" class="empty-icon"></ion-icon>
          <p>Aucune ressource disponible.</p>
        </div>

        <div v-else class="resources-grid">
          <div v-for="res in filteredResources" :key="res.id"
            class="premium-card resource-card"
            @click="openResource(res)">
            <div class="res-icon-box" :class="res.type">
              {{ getFileIcon(res.type, res.mimetype) }}
            </div>
            <div class="res-info">
              <h3>{{ res.name }}</h3>
              <p>{{ getSubjectDisplay(res) }} · {{ getTeacherDisplay(res) }}</p>
              
              <!-- Multiple Attached Files (if > 1) -->
              <div v-if="res.attachments && res.attachments.length > 1" class="res-files-sublist" @click.stop>
                <div class="res-files-count">
                  <ion-icon :icon="attachOutline"></ion-icon>
                  <span>{{ res.attachments.length }} fichiers disponibles :</span>
                </div>
                <div class="res-files-chips">
                  <div 
                    v-for="(att, idx) in res.attachments" 
                    :key="att.id || idx" 
                    class="res-file-chip"
                    @click.stop="downloadSingleAttachment(att)"
                  >
                    <span>{{ att.name }}</span>
                    <span v-if="att.size" class="res-chip-size">({{ att.size }})</span>
                    <ion-icon :icon="downloadOutline"></ion-icon>
                  </div>
                </div>
              </div>

              <div class="res-meta">
                <span class="res-size">{{ res.size || (res.attachments && res.attachments.length > 0 ? res.attachments.length + ' fichier(s)' : '') }}</span>
                <span class="res-date">{{ formatDate(res.date || res.create_date) }}</span>
              </div>
            </div>
            <ion-button fill="clear" size="small" @click.stop="downloadResource(res)">
              <ion-icon slot="icon-only" :icon="downloadOutline"></ion-icon>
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
  IonButtons, IonBackButton, IonMenuButton, IonIcon, IonSpinner, IonButton, onIonViewWillEnter
} from '@ionic/vue';
import { searchOutline, documentOutline, downloadOutline, attachOutline } from 'ionicons/icons';
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { odoo } from '@/services/odoo';
import { apiRequest, getApiBaseUrl } from '@/services/api';
import { useRouter } from 'vue-router';
import StudentHeaderBadge from '@/components/StudentHeaderBadge.vue';

const router = useRouter();
const isAdmin = computed(() => localStorage.getItem('is_admin') === 'true');
const loading = ref(true);
const searchQuery = ref('');
const activeCategory = ref('all');

const categories = [
  { id: 'all', icon: '🗂️', label: 'Tout' },
  { id: 'pdf', icon: '📄', label: 'PDF' },
  { id: 'video', icon: '🎥', label: 'Vidéos' },
  { id: 'image', icon: '🖼️', label: 'Images' },
  { id: 'doc', icon: '📝', label: 'Documents' },
];

const resources = ref<any[]>([]);

const getSubjectDisplay = (res: any) => {
  if (res.subject) return res.subject;
  if (Array.isArray(res.subject_id) && res.subject_id.length > 1) return res.subject_id[1];
  return 'Général';
};

const getTeacherDisplay = (res: any) => {
  if (res.teacher) return res.teacher;
  if (Array.isArray(res.teacher_id) && res.teacher_id.length > 1) return res.teacher_id[1];
  return '';
};

const filteredResources = computed(() => {
  let res = resources.value;
  if (activeCategory.value !== 'all') {
    res = res.filter(r => (r.type || '').includes(activeCategory.value) || (r.mimetype || '').includes(activeCategory.value));
  }
  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase();
    res = res.filter(r =>
      (r.name || '').toLowerCase().includes(q) ||
      getSubjectDisplay(r).toLowerCase().includes(q) ||
      getTeacherDisplay(r).toLowerCase().includes(q)
    );
  }
  return res;
});

const getFileIcon = (type: string, mime: string) => {
  if ((mime || '').includes('pdf') || type === 'pdf') return '📄';
  if ((mime || '').includes('video') || type === 'video') return '🎥';
  if ((mime || '').includes('image') || type === 'image') return '🖼️';
  if ((mime || '').includes('word') || (mime || '').includes('document')) return '📝';
  if ((mime || '').includes('excel') || (mime || '').includes('sheet')) return '📊';
  if ((mime || '').includes('powerpoint') || (mime || '').includes('presentation')) return '📊';
  return '📁';
};

const formatDate = (d: string) => d ? new Date(d).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '';

const openResource = (res: any) => {
  if (res.attachments && res.attachments.length > 0 && res.attachments[0].url) {
    const baseUrl = getApiBaseUrl();
    const targetUrl = res.attachments[0].url.startsWith('http') ? res.attachments[0].url : `${baseUrl}${res.attachments[0].url}`;
    window.open(targetUrl, '_blank');
  } else if (res.id) {
    const baseUrl = getApiBaseUrl();
    const viewUrl = `${baseUrl}/api/school/resources/view/${res.id}`;
    window.open(viewUrl, '_blank');
  } else if (res.datas) {
    try {
      const byteCharacters = atob(res.datas);
      const byteNumbers = new Array(byteCharacters.length);
      for (let i = 0; i < byteCharacters.length; i++) {
        byteNumbers[i] = byteCharacters.charCodeAt(i);
      }
      const byteArray = new Uint8Array(byteNumbers);
      const blob = new Blob([byteArray], { type: res.mimetype || 'application/pdf' });
      const blobUrl = URL.createObjectURL(blob);
      window.open(blobUrl, '_blank');
    } catch (e) {
      console.error('Erreur ouverture ressource blob:', e);
    }
  } else if (res.url) {
    const targetUrl = res.url.startsWith('http') ? res.url : `https://${res.url}`;
    window.open(targetUrl, '_blank');
  }
};

const downloadSingleAttachment = (att: any) => {
  if (!att) return;
  if (att.url) {
    const baseUrl = getApiBaseUrl();
    const downloadUrl = att.url.startsWith('http') ? att.url : `${baseUrl}${att.url}`;
    const link = document.createElement('a');
    link.href = downloadUrl;
    link.setAttribute('download', att.name || 'document.pdf');
    link.target = '_blank';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  } else if (att.datas) {
    try {
      const byteCharacters = atob(att.datas);
      const byteNumbers = new Array(byteCharacters.length);
      for (let i = 0; i < byteCharacters.length; i++) {
        byteNumbers[i] = byteCharacters.charCodeAt(i);
      }
      const byteArray = new Uint8Array(byteNumbers);
      const blob = new Blob([byteArray], { type: att.mimetype || 'application/pdf' });
      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = att.name || 'document.pdf';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
    } catch (e) {
      console.error('Erreur téléchargement fichier:', e);
    }
  }
};

const downloadResource = (res: any) => {
  if (res.attachments && res.attachments.length === 1) {
    downloadSingleAttachment(res.attachments[0]);
    return;
  }
  if (res.id) {
    const baseUrl = getApiBaseUrl();
    const downloadUrl = `${baseUrl}/api/school/resources/download/${res.id}`;
    const link = document.createElement('a');
    link.href = downloadUrl;
    link.setAttribute('download', res.name || 'ressource.pdf');
    link.target = '_blank';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  } else if (res.datas) {
    try {
      const byteCharacters = atob(res.datas);
      const byteNumbers = new Array(byteCharacters.length);
      for (let i = 0; i < byteCharacters.length; i++) {
        byteNumbers[i] = byteCharacters.charCodeAt(i);
      }
      const byteArray = new Uint8Array(byteNumbers);
      const blob = new Blob([byteArray], { type: res.mimetype || 'application/pdf' });
      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = res.name || 'ressource.pdf';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
    } catch (e) {
      console.error('Erreur téléchargement ressource blob:', e);
    }
  } else if (res.url) {
    const targetUrl = res.url.startsWith('http') ? res.url : `https://${res.url}`;
    const link = document.createElement('a');
    link.href = targetUrl;
    link.target = '_blank';
    link.download = res.name || 'ressource';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }
};

const fetchData = async () => {
  loading.value = true;
  const config = odoo.userConfig;
  if (!config) { router.replace('/login'); return; }
  try {
    const selectedId = odoo.selectedStudentId;
    let student = null;
    if (selectedId && !isAdmin.value) {
      const students = await apiRequest('/api/school/student', { email: config.email }).catch(() => []);
      student = students.find((s: any) => s.id === selectedId) || null;
    }

    if (student) {
      resources.value = await apiRequest('/api/school/resources', {
        student_id: student.id,
        level_id: student.level_id?.[0]
      });
    } else {
      resources.value = await apiRequest('/api/school/resources', {});
    }
  } catch (e) {
    resources.value = [
      { id: 1, name: 'Cours de Mathématiques - Chapitre 5', subject: 'Mathématiques', teacher: 'M. Dubois', type: 'pdf', mimetype: 'application/pdf', date: new Date().toISOString(), url: null, attachments: [] },
      { id: 2, name: 'Exercices de Français - Conjugaison', subject: 'Français', teacher: 'Mme. Martin', type: 'doc', mimetype: 'application/msword', date: new Date(Date.now() - 86400000).toISOString(), url: null, attachments: [] },
      { id: 3, name: 'Carte du Monde - Histoire-Géo', subject: 'Histoire-Géo', teacher: 'M. Alaoui', type: 'image', mimetype: 'image/jpeg', date: new Date(Date.now() - 2 * 86400000).toISOString(), url: null, attachments: [] },
      { id: 4, name: 'Résumé Sciences Naturelles S1', subject: 'Sciences', teacher: 'Mme. Benali', type: 'pdf', mimetype: 'application/pdf', date: new Date(Date.now() - 3 * 86400000).toISOString(), url: null, attachments: [] },
    ];
  } finally {
    loading.value = false;
  }
};

const handleStudentChanged = () => {
  fetchData();
};

onIonViewWillEnter(() => fetchData());
onMounted(() => {
  fetchData();
  window.addEventListener('student-changed', handleStudentChanged);
});
onUnmounted(() => {
  window.removeEventListener('student-changed', handleStudentChanged);
});
</script>

<style scoped>
.gray-bg { --background: #f8fafc; }
.page-hero { text-align: center; padding: 20px 0 25px; }
.hero-icon { font-size: 3rem; margin-bottom: 10px; }
.page-hero h1 { margin: 0; font-size: 1.5rem; font-weight: 800; color: #1e293b; }
.page-hero p { margin: 5px 0 0; color: #64748b; font-size: 0.9rem; }
.loading-center { display: flex; flex-direction: column; align-items: center; padding: 60px 0; gap: 15px; }

.search-box {
  display: flex; align-items: center; gap: 10px;
  background: white; border-radius: 14px; padding: 12px 16px;
  box-shadow: 0 2px 10px rgba(0,0,0,0.06); margin-bottom: 15px;
}
.search-icon { font-size: 1.1rem; color: #94a3b8; flex-shrink: 0; }
.search-input { border: none; outline: none; flex: 1; font-size: 0.95rem; color: #1e293b; background: transparent; }
.search-input::placeholder { color: #94a3b8; }

.category-scroll {
  display: flex; gap: 10px; overflow-x: auto; padding-bottom: 12px;
  margin-bottom: 20px; scrollbar-width: none;
}
.category-scroll::-webkit-scrollbar { display: none; }
.cat-chip {
  padding: 8px 16px; border-radius: 50px; border: 1.5px solid #e2e8f0;
  font-size: 0.8rem; font-weight: 700; color: #64748b; white-space: nowrap;
  background: white; cursor: pointer; transition: all 0.2s;
}
.cat-chip.active { background: #6366f1; color: white; border-color: #6366f1; }

.empty-state-card { text-align: center; padding: 50px 20px; background: white; border-radius: 20px; color: #94a3b8; }
.empty-icon { font-size: 3rem; color: #cbd5e1; margin-bottom: 10px; display: block; }

.resources-grid { display: flex; flex-direction: column; gap: 12px; }
.resource-card {
  display: flex; align-items: center; gap: 15px; padding: 14px 16px;
  background: white; cursor: pointer; transition: transform 0.2s;
}
.resource-card:active { transform: scale(0.98); }
.res-icon-box {
  width: 50px; height: 50px; border-radius: 14px;
  display: flex; align-items: center; justify-content: center;
  font-size: 1.6rem; flex-shrink: 0; background: #f1f5f9;
}
.res-info { flex: 1; min-width: 0; }
.res-info h3 { margin: 0; font-size: 0.95rem; font-weight: 700; color: #1e293b; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.res-info p { margin: 3px 0 5px; font-size: 0.75rem; color: #64748b; }
.res-meta { display: flex; gap: 10px; }
.res-size, .res-date { font-size: 0.7rem; color: #94a3b8; font-weight: 600; }

.res-files-sublist {
  margin: 6px 0 8px;
  padding: 6px 8px;
  background: #f8fafc;
  border-radius: 8px;
  border: 1px dashed #cbd5e1;
}

.res-files-count {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 0.72rem;
  font-weight: 700;
  color: #475569;
  margin-bottom: 4px;
}

.res-files-chips {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.res-file-chip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  background: #ffffff;
  padding: 4px 8px;
  border-radius: 6px;
  border: 1px solid #e2e8f0;
  font-size: 0.75rem;
  font-weight: 600;
  color: #4338ca;
  cursor: pointer;
  transition: background 0.15s ease;
}

.res-file-chip:active {
  background: #eef2ff;
}

.res-chip-size {
  font-size: 0.68rem;
  color: #94a3b8;
  font-weight: 500;
}
</style>
