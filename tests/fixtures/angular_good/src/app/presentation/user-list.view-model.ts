import { UserService } from '../domain/services/user.service';
import { User } from '../domain/models/user.model';

export type UserListEffect = { type: 'loadFailed' };

export class UserListViewModel {
  private readonly _users = signal<User[]>([]);
  private readonly _effect = new Subject<UserListEffect>();
  readonly output = { users: this._users.asReadonly() };
  readonly effect$ = this._effect.asObservable();
  constructor(private userService: UserService) {}
  async load(): Promise<void> { this._users.set(await this.userService.getUsers()); }
}
