import { Component, inject } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { TPipe } from '../../core/i18n/i18n';

@Component({
  imports: [TPipe],
  selector: 'app-placeholder',
  template: `<h1 class="text-2xl font-semibold">{{ title | t }}</h1>`,
})
export class Placeholder {
  title = inject(ActivatedRoute).snapshot.data['title'];
}