import { HttpErrorResponse, HttpEventType, HttpResponse } from '@angular/common/http';
import { Component, computed, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { filter, map, tap } from 'rxjs';
import { AgentService } from '../../../services/agent.service';
import { ArchiveService } from '../../../services/archive.service';
import { Archive } from '../../../models/archive.model';
import { environment } from '../../../../environments/environment';

type ArchiveSource = 'server' | 'files' | 'folder';

@Component({
  selector: 'app-new-archive-modal',
  imports: [FormsModule],
  templateUrl: './new-archive-modal.html',
  styleUrl: './new-archive-modal.css',
})
export class NewArchiveModal {
  readonly headless = environment.headless;
  isOpen = input.required<boolean>();

  closed = output<void>();
  archiveCreated = output<Archive>();

  archiveName = signal('');
  source = signal<ArchiveSource>('server');
  folderPath = signal('');
  files = signal<readonly File[]>([]);
  uploadProgress = signal<number | null>(null);
  ocrEnabled = signal(false);
  agentUnavailable = signal(false);
  selectingFolder = signal(false);
  submitting = signal(false);
  submitError = signal<string | null>(null);
  canSubmit = computed(() => Boolean(
    this.archiveName().trim()
    && (this.source() === 'server' ? this.folderPath().trim() : this.files().length)
    && !this.submitting()
  ));

  constructor(
    private agentService: AgentService,
    private archiveService: ArchiveService,
  ) {}

  close(): void {
    if (this.submitting()) return;
    this.reset();
    this.closed.emit();
  }

  onBackdropClick(event: MouseEvent): void {
    if (event.target === event.currentTarget) {
      this.close();
    }
  }

  selectSource(source: ArchiveSource): void {
    this.source.set(source);
    this.files.set([]);
    this.submitError.set(null);
  }

  selectFiles(input: HTMLInputElement): void {
    this.files.set(Array.from(input.files ?? []));
    this.submitError.set(null);
  }

  selectFolder(): void {
    this.agentUnavailable.set(false);
    this.selectingFolder.set(true);

    this.agentService.checkHealth().subscribe((status) => {
      if (!status.available) {
        this.agentUnavailable.set(true);
        this.selectingFolder.set(false);
        return;
      }

      this.agentService.pickFolder().subscribe({
        next: (result) => {
          this.folderPath.set(result.path);
          this.selectingFolder.set(false);
        },
        error: () => {
          this.agentUnavailable.set(true);
          this.selectingFolder.set(false);
        },
      });
    });
  }

  submit(): void {
    if (!this.canSubmit()) return;

    this.submitting.set(true);
    this.submitError.set(null);
    this.uploadProgress.set(null);

    const name = this.archiveName().trim();
    const ocrEnabled = this.ocrEnabled();
    const request = this.source() === 'server'
      ? this.archiveService.create(name, this.folderPath(), ocrEnabled)
      : this.archiveService.upload(name, this.files(), ocrEnabled).pipe(
        tap((event) => {
          if (event.type === HttpEventType.UploadProgress && event.total) {
            this.uploadProgress.set(Math.floor(100 * event.loaded / event.total));
          }
        }),
        filter((event): event is HttpResponse<Archive> => event.type === HttpEventType.Response),
        map((event) => event.body!),
      );

    request.subscribe({
      next: (archive) => {
        this.archiveCreated.emit(archive);
        this.reset();
      },
      error: (err: HttpErrorResponse) => {
        const detail = err.error?.detail;
        if (err.status === 413) {
          this.submitError.set('De upload is te groot. Selecteer maximaal 2 GiB per archief.');
        } else {
          this.submitError.set(typeof detail === 'string' ? detail : 'Er is een fout opgetreden.');
        }
        this.submitting.set(false);
      },
    });
  }

  onToggleOcr(value: boolean): void {
    this.ocrEnabled.set(value);
  }

  private reset(): void {
    this.archiveName.set('');
    this.source.set('server');
    this.folderPath.set('');
    this.files.set([]);
    this.uploadProgress.set(null);
    this.ocrEnabled.set(false);
    this.agentUnavailable.set(false);
    this.submitError.set(null);
    this.submitting.set(false);
  }
}
