import { Component, inject } from '@angular/core';
import { ActivatedRoute } from '@angular/router';

@Component({
  selector: 'app-placeholder',
  template: `<h1 class="text-2xl font-semibold">{{ title }}</h1>`,
})
export class Placeholder {
  title = inject(ActivatedRoute).snapshot.data['title'];
}