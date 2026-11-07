import { Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';
@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './shell.html',
  styleUrl: './shell.scss',
})
export class Shell {
  
  auth = inject(AuthService);
  private router = inject(Router);
  links = computed(() => {
    const role = this.auth.role();
    const l = [
      { to: '/', label: 'Home', exact: true },
      { to: '/transfer', label: 'Transfer', exact: false },
    ];
    if (role === 'operator' || role === 'admin') {
      l.push({ to: '/backoffice', label: 'Backoffice', exact: false });
    }
    return l;
  });

  logout() {
  this.auth.logout().subscribe(() => this.router.navigateByUrl('/login'));
}


  dark = signal(matchMedia('(prefers-color-scheme: dark)').matches);

  toggleTheme() {
    this.dark.update(v => !v);
    document.documentElement.style.colorScheme = this.dark() ? 'dark' : 'light';
  }
}