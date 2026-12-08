import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import { DemoClock } from '../fraud.model';
import { TPipe } from '../../../core/i18n/i18n';

@Component({
  selector: 'app-demo-clock',
  imports: [TPipe, DatePipe, MatButtonModule],
  templateUrl: './demo-clock.html',
  styleUrl: './demo-clock.scss',
})
export class DemoClockPage implements OnInit {
  private api = inject(ApiService);
  clock = signal<DemoClock | null>(null);
  error = signal<string | null>(null);
  busy = signal(false);
  steps = [1, 7, 30, 90];

  ngOnInit() { this.apply(this.api.demoClock()); }

  advance(days: number) { this.apply(this.api.demoClockAdvance(days)); }
  reset() { this.apply(this.api.demoClockReset()); }

  private apply(req: ReturnType<ApiService['demoClock']>) {
    this.busy.set(true);
    this.error.set(null);
    req.subscribe({
      next: c => { this.clock.set(c); this.busy.set(false); },
      error: e => { this.error.set(errorMessage(e)); this.busy.set(false); },
    });
  }
}
