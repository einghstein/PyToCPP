from typing import NamedTuple


class Employee(NamedTuple):
    name: str
    dept: str
    salary: int
    level: int = 1

    def raised(self, pct: int) -> "Employee":
        return self._replace(salary=self.salary * (100 + pct) // 100)


staff: list[Employee] = [
    Employee("ivy", "eng", 120_000, 3),
    Employee("sam", "ops", 90_000),
    Employee("lee", "eng", 100_000, 2),
]
print(staff[0])
name, dept, salary, level = staff[1]
print(name, dept, salary, level, staff[1][0], staff[1][-1], len(staff[1]))
print(staff[2].raised(10))
print(staff[2])
by_dept: dict[str, list[Employee]] = {}
for e in staff:
    by_dept.setdefault(e.dept, []).append(e)
for d, members in by_dept.items():
    print(d, [m.name for m in members], sum(m.salary for m in members))
print([e.name for e in sorted(staff, key=lambda e: e.salary)])
print(sorted(staff)[0].name)
print(staff[0] == ("ivy", "eng", 120000, 3), staff[0]._asdict())
